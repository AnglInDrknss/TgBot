"""Экспорт и анализ данных опросов с использованием pandas и scikit-learn."""
import pandas as pd
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker
import os
from dotenv import load_dotenv
from db_models import User, Response, Question, Survey
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.cluster import KMeans
import json

load_dotenv()
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./survey_bot.db")


class DataExporter:
    """Класс для экспорта данных опросов в pandas DataFrame и Excel/CSV."""
    
    def __init__(self, database_url=DATABASE_URL):
        self.engine = create_engine(database_url, echo=False)
        self.SessionLocal = sessionmaker(bind=self.engine)
    
    def export_responses_to_dataframe(self, survey_id: int = None) -> pd.DataFrame:
        """
        Экспорт всех ответов в pandas DataFrame.
        
        Returns:
            DataFrame с колонками: user_id, group, question_id, question_text, answer, latency
        """
        session = self.SessionLocal()
        try:
            from db_models import Answer
            query = session.query(
                User.user_id,
                Response.variant_group,
                Question.id.label('question_id'),
                Question.text.label('question_text'),
                Answer.answer_text.label('answer'),
                Response.timestamp_start.label('timestamp_start'),
                Response.timestamp_end.label('timestamp_end'),
                Response.raw.label('raw')
            ).join(Response, User.user_id == Response.user_id) \
             .join(Question, Response.question_id == Question.id) \
             .join(Survey, Response.survey_id == Survey.id) \
             .join(Answer, Response.answer_id == Answer.id)
            
            if survey_id:
                query = query.filter(Survey.id == survey_id)
            
            # Convert to list of dicts then to DataFrame
            rows = []
            for user_id, group, q_id, q_text, answer, timestamp_start, timestamp_end, raw in query.all():
                rows.append({
                    'user_id': user_id,
                    'group': group.value if hasattr(group, 'value') else group,
                    'question_id': q_id,
                    'question_text': q_text,
                    'answer': answer,
                    'timestamp_start': timestamp_start,
                    'timestamp_end': timestamp_end,
                    'raw': raw
                })
            df = pd.DataFrame(rows)
            def extract_latency(raw):
                if not raw:
                    return None
                # If already dict
                if isinstance(raw, dict):
                    latency = raw.get('latency')
                    if latency is not None:
                        try:
                            return float(latency)
                        except Exception:
                            return None
                    # If not present, try to compute from timestamps
                    try:
                        ts_start = float(raw.get('timestamp_start', 0))
                        ts_end = float(raw.get('timestamp_end', 0))
                        if ts_start and ts_end:
                            return round(ts_end - ts_start, 2)
                    except Exception:
                        return None
                    return None
                # If string, try to parse JSON
                try:
                    obj = json.loads(raw)
                    latency = obj.get('latency')
                    if latency is not None:
                        try:
                            return float(latency)
                        except Exception:
                            return None
                    # If not present, try to compute from timestamps
                    try:
                        ts_start = float(obj.get('timestamp_start', 0))
                        ts_end = float(obj.get('timestamp_end', 0))
                        if ts_start and ts_end:
                            return round(ts_end - ts_start, 2)
                    except Exception:
                        return None
                    return None
                except Exception:
                    return None

            if not df.empty and 'raw' in df.columns:
                df['latency'] = df['raw'].apply(extract_latency)
            return df
        finally:
            session.close()
    
    def export_features_matrix(self, survey_id: int = None) -> pd.DataFrame:
        """
        Экспорт данных в формате матрицы: пользователи × вопросы.
        
        Returns:
            DataFrame где строки = пользователи, столбцы = вопросы (q1, q2, ...) + group + latency
        """
        df = self.export_responses_to_dataframe(survey_id)
        if df.empty:
            return pd.DataFrame()
        
        # Преобразуем в формат: строки = пользователи, столбцы = вопросы
        pivot_df = df.pivot_table(
            index='user_id',
            columns='question_id',
            values='answer',
            aggfunc='first'
        )
        
        # Добавляем колонку с группой пользователя (A/B)
        group_map = df.drop_duplicates('user_id')[['user_id', 'group']].set_index('user_id')
        pivot_df = pivot_df.join(group_map)
        pivot_df.columns = [f'q{col}' if isinstance(col, int) else col for col in pivot_df.columns]
        result = pivot_df.reset_index()

        # Добавляем среднее время ответа (latency) для каждого пользователя
        if 'latency' in df.columns:
            latency_map = df.groupby('user_id')['latency'].mean()
            result = result.merge(latency_map.round(2), on='user_id', how='left')
        # Альтернатива: вычисляем latency из timestamp'ов
        elif 'timestamp_start' in df.columns and 'timestamp_end' in df.columns:
            try:
                df['latency'] = df['timestamp_end'].astype(float) - df['timestamp_start'].astype(float)
            except Exception:
                try:
                    df['latency'] = df['timestamp_end'].apply(float) - df['timestamp_start'].apply(float)
                except Exception:
                    df['latency'] = None
            latency_map = df.groupby('user_id')['latency'].mean()
            result = result.merge(latency_map.round(2), on='user_id', how='left')
        return result
    def encode_answers(self, df: pd.DataFrame) -> tuple:
        """
        Кодирование категориальных ответов в числовые значения.
        
        Returns:
            (encoded_df, encoders_dict) - закодированный DataFrame и словарь энкодеров
        """
        df_encoded = df.copy()
        encoders = {}
        
        # Кодируем колонки с ответами (пропускаем user_id, group и latency)
        for col in df.columns:
            if col not in ['user_id', 'group', 'latency']:
                le = LabelEncoder()
                df_encoded[col] = le.fit_transform(df[col].astype(str))
                encoders[col] = le
        
        return df_encoded, encoders
    
    def export_to_csv(self, output_path: str, survey_id: int = None):
        """Экспорт матрицы данных в CSV файл."""
        df = self.export_features_matrix(survey_id)
    
        if df.empty:
            print("Нет данных для экспорта")
            return df
    
        # Переупорядочиваем столбцы: user_id, q1, q2, q3..., group, latency
        cols = ['user_id']
    
    # Добавляем вопросы в правильном порядке (q1, q2, q3...)
        question_cols = sorted([c for c in df.columns if c.startswith('q')], 
                          key=lambda x: int(x[1:]))
        cols.extend(question_cols)
    
    # Добавляем группу в конец
        if 'group' in df.columns:
            cols.append('group')
    
    # Выбираем только эти столбцы в нужном порядке
        df = df[cols]
    
        df.to_csv(output_path, index=False)
        print(f"Exported to {output_path}")
        return df
    
    def export_to_excel(self, output_path: str, survey_id: int = None):
        """Экспорт данных опроса в Excel с несколькими листами (статистика, A/B сравнение, ответы)."""
        print(f"Экспорт данных опроса в {output_path}...")
        
        # Получаем данные из БД
        df_raw = self.export_responses_to_dataframe(survey_id)
        if df_raw.empty:
            print("Нет данных для экспорта")
            return
        
        # Получаем матрицу признаков
        df_features = self.export_features_matrix(survey_id)
        
        # Упорядочиваем колонки в матрице признаков
        if not df_features.empty:
            cols = ['user_id']
            question_cols = sorted([c for c in df_features.columns if c.startswith('q')], 
                                  key=lambda x: int(x[1:]))
            cols.extend(question_cols)
            if 'group' in df_features.columns:
                cols.append('group')
            if 'latency' in df_features.columns:
                cols.append('latency')
            df_features = df_features[[c for c in cols if c in df_features.columns]]
        
        # Записываем в Excel
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            from openpyxl.chart import BarChart, Reference
            from openpyxl.formatting.rule import DataBarRule
            from openpyxl.styles import Alignment, Font, PatternFill
            from openpyxl.utils import get_column_letter
            import re

            stats_sheet = writer.book.create_sheet('Статистика', 0)
            stats_sheet.sheet_view.showGridLines = False
            stats_sheet.sheet_view.zoomScale = 90
            stats_sheet.freeze_panes = 'A2'
            title_fill = PatternFill('solid', fgColor='173B57')
            header_fill = PatternFill('solid', fgColor='2D7184')
            stripe_fill = PatternFill('solid', fgColor='F1F6F8')
            yes_no_tokens = {'yes', 'no', 'да', 'нет', 'y', 'n', 'true', 'false'}
            numeric_answer_pattern = re.compile(
                r'([-+]?(?:\d+(?:\.\d*)?|\.\d+))'
                r'(?:%|₽|руб(?:\.|лей|ля|ль)?|р\.?|сом(?:а|ов)?|kgs?|usd|eur|'
                r'мин(?:\.|ут|ута|уты)?|ч(?:\.|ас|аса|асов)?|час(?:а|ов)?|балл(?:а|ов)?)?'
            )

            def parse_numeric_answer(answer):
                normalized = str(answer).strip().casefold()
                normalized = normalized.replace('\u00a0', ' ').replace(' ', '').replace(',', '.')
                match = numeric_answer_pattern.fullmatch(normalized)
                return float(match.group(1)) if match else None

            question_ids = sorted(df_raw['question_id'].dropna().unique())
            row_cursor = 1
            question_number = 0
            for q_id in question_ids:
                question_data = df_raw[df_raw['question_id'] == q_id].copy()
                question_data['answer'] = question_data['answer'].fillna('').astype(str).str.strip()
                question_data = question_data[question_data['answer'] != '']
                if question_data.empty:
                    continue

                question_number += 1
                question_text = str(question_data['question_text'].iloc[0])
                answer_tokens = question_data['answer'].map(
                    lambda answer: re.sub(r'[\W_]+', '', answer.casefold())
                )
                is_yes_no_question = not answer_tokens.empty and set(answer_tokens).issubset(yes_no_tokens)
                numeric_answers = question_data['answer'].map(parse_numeric_answer)
                is_numeric_question = not is_yes_no_question and numeric_answers.notna().all()
                if 'group' in question_data.columns:
                    question_data['group_label'] = question_data['group'].fillna('Без группы').astype(str)
                    group_labels = list(pd.unique(question_data['group_label']))
                else:
                    question_data['group_label'] = 'Все участники'
                    group_labels = ['Все участники']

                if is_numeric_question:
                    question_data['numeric_answer'] = numeric_answers
                    group_means = {
                        label: question_data.loc[
                            question_data['group_label'] == label, 'numeric_answer'
                        ].mean()
                        for label in group_labels
                    }
                    has_ab_groups = 'A' in group_means and 'B' in group_means
                    headers = ['Метрика'] + [
                        f'Группа {label}' if label != 'Все участники' else label
                        for label in group_labels
                    ]
                    table_row = ['Средний ответ'] + [group_means[label] for label in group_labels]
                    if has_ab_groups:
                        headers.append('Разница B − A')
                        table_row.append(group_means['B'] - group_means['A'])
                    table_rows = [table_row]
                    chart_data_end_column = len(group_labels) + 1
                    chart_axis_title = 'Средний ответ'
                    chart_title = 'Средние значения по группам'
                else:
                    answer_order = question_data['answer'].value_counts().index.tolist()
                    headers = ['Вариант ответа'] + [
                        f'Группа {label}' if label != 'Все участники' else label
                        for label in group_labels
                    ]
                    table_rows = []
                    for answer in answer_order:
                        table_row = [answer]
                        for group_label in group_labels:
                            group_answers = question_data[
                                question_data['group_label'] == group_label
                            ]['answer']
                            share = group_answers.eq(answer).sum() / len(group_answers)
                            table_row.append(share)
                        table_rows.append(table_row)
                    chart_data_end_column = len(headers)
                    chart_axis_title = 'Доля ответов'
                    chart_title = 'Распределение ответов по группам'

                table_width = len(headers)
                title_row = row_cursor
                header_row = title_row + 1
                first_data_row = header_row + 1
                last_data_row = first_data_row + len(table_rows) - 1

                stats_sheet.merge_cells(start_row=title_row, start_column=1,
                                        end_row=title_row, end_column=table_width)
                title_cell = stats_sheet.cell(title_row, 1, f'Вопрос {question_number} — {question_text}')
                title_cell.fill = title_fill
                title_cell.font = Font(color='FFFFFF', bold=True, size=12)
                title_cell.alignment = Alignment(vertical='center', wrap_text=True)
                stats_sheet.row_dimensions[title_row].height = 34

                for column_index, label in enumerate(headers, start=1):
                    cell = stats_sheet.cell(header_row, column_index, label)
                    cell.fill = header_fill
                    cell.font = Font(color='FFFFFF', bold=True)
                    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

                for answer_index, table_row in enumerate(table_rows):
                    data_row = first_data_row + answer_index
                    for column_index, value in enumerate(table_row, start=1):
                        cell = stats_sheet.cell(data_row, column_index, value)
                        cell.alignment = Alignment(vertical='center', wrap_text=True)
                        if column_index > 1:
                            cell.number_format = '0.00' if is_numeric_question else '0%'
                        if answer_index % 2 == 1:
                            cell.fill = stripe_fill

                chart = BarChart()
                chart.type = 'bar'
                chart.style = 10
                chart.title = f'{chart_title}: {question_text[:90]}'
                chart.x_axis.title = chart_axis_title
                chart.x_axis.numFmt = '0.00' if is_numeric_question else '0%'
                if not is_numeric_question:
                    chart.x_axis.scaling.max = 1
                chart.y_axis.title = None
                chart.height = max(7, min(13, 5 + len(table_rows) * 0.25))
                chart.width = 17
                if len(group_labels) > 1:
                    chart.legend.position = 'b'
                else:
                    chart.legend = None
                values = Reference(stats_sheet, min_col=2, max_col=chart_data_end_column,
                                   min_row=header_row, max_row=last_data_row)
                categories = Reference(stats_sheet, min_col=1,
                                       min_row=first_data_row, max_row=last_data_row)
                chart.add_data(values, titles_from_data=True)
                chart.set_categories(categories)
                stats_sheet.add_chart(chart, f'{get_column_letter(table_width + 2)}{title_row}')

                if not is_numeric_question and last_data_row >= first_data_row:
                    stats_sheet.conditional_formatting.add(
                        f'B{first_data_row}:{get_column_letter(table_width)}{last_data_row}',
                        DataBarRule(start_type='num', start_value=0,
                                    end_type='num', end_value=1, color='52B788')
                    )
                row_cursor = max(last_data_row + 3, title_row + 18, title_row + len(table_rows) + 4)

            if question_number == 0:
                stats_sheet['A1'] = 'Нет данных для статистики'
                stats_sheet['A1'].font = Font(color='173B57', bold=True, size=14)

            stats_sheet.column_dimensions['A'].width = 42
            for column_index in range(2, max(3, stats_sheet.max_column + 1)):
                stats_sheet.column_dimensions[get_column_letter(column_index)].width = 16

            # Лист с подробными ответами
            df_raw.to_excel(writer, sheet_name='Все_ответы', index=False)
            
            # Лист с матрицей признаков (пользователи × вопросы)
            if not df_features.empty:
                df_features.to_excel(writer, sheet_name='Матрица_данных', index=False)
            
            # Общий стиль для детальных таблиц
            for sheet_name in writer.sheets:
                worksheet = writer.sheets[sheet_name]
                worksheet.sheet_view.showGridLines = False
                if sheet_name != 'Статистика':
                    worksheet.freeze_panes = 'A2'
                    worksheet.auto_filter.ref = worksheet.dimensions
                    for cell in worksheet[1]:
                        cell.fill = header_fill
                        cell.font = Font(color='FFFFFF', bold=True)
                for column_index, column in enumerate(worksheet.columns, start=1):
                    max_length = 0
                    column_letter = get_column_letter(column_index)
                    for cell in column:
                        try:
                            if len(str(cell.value)) > max_length:
                                max_length = len(str(cell.value))
                        except:
                            pass
                    adjusted_width = min(max_length + 2, 50)
                    if sheet_name == 'Статистика' and column_letter == 'A':
                        continue
                    worksheet.column_dimensions[column_letter].width = adjusted_width
        
    
    def get_survey_statistics(self, survey_id: int = None) -> dict:
        """Получить базовую статистику по ответам."""
        session = self.SessionLocal()
        try:
            query = session.query(Response).join(User, Response.user_id == User.user_id)
            if survey_id:
                query = query.filter(Response.survey_id == survey_id)
            
            total_responses = query.count()
            
            # Подсчитываем уникальных пользователей
            unique_users_query = session.query(func.count(func.distinct(Response.user_id)))
            if survey_id:
                unique_users_query = unique_users_query.filter(Response.survey_id == survey_id)
            unique_users = unique_users_query.scalar() or 0
            
            # Подсчитываем по группам (A/B)
            group_counts = {}
            if survey_id:
                query_by_group = session.query(Response.variant_group, func.count(Response.id)) \
                    .join(User, User.user_id == Response.user_id) \
                    .filter(Response.survey_id == survey_id) \
                    .group_by(Response.variant_group).all()
                for group, count in query_by_group:
                    group_counts[str(group.value if hasattr(group, 'value') else group)] = count
            
            return {
                'total_responses': total_responses,
                'unique_users': unique_users,
                'group_counts': group_counts
            }
        finally:
            session.close()


def cluster_users(df: pd.DataFrame, n_clusters: int = 2, exclude_latency: bool = True) -> tuple:
    """
    Cluster users based on their answers using KMeans.
    
    Args:
        df: DataFrame with encoded features (output of encode_answers)
        n_clusters: Number of clusters
        exclude_latency: Exclude latency column from clustering (default: True)
    
    Returns:
        Tuple of (cluster_labels, scaler, feature_cols) or (None, None, None) if not enough data
    """
    # Select only numeric columns (exclude user_id, group, and optionally latency)
    excluded_cols = ['user_id', 'group']
    if exclude_latency:
        excluded_cols.append('latency')
    
    feature_cols = [col for col in df.columns if col not in excluded_cols]
    
    if not feature_cols:
        print("No numeric features to cluster")
        return None, None, None
    
    # Check for missing values
    missing_counts = df[feature_cols].isnull().sum(axis=1)
    users_with_missing = missing_counts[missing_counts > 0]
    
    if len(users_with_missing) > 0:
        print(f"Warning: {len(users_with_missing)} users have missing values")
        # Fill missing values with median (better than 0)
        X = df[feature_cols].copy()
        for col in feature_cols:
            if X[col].isnull().any():
                median_val = X[col].median()
                X[col] = X[col].fillna(median_val)
        X = X.values
    else:
        X = df[feature_cols].values
    
    # Check if we have enough samples
    n_samples = X.shape[0]
    if n_samples < n_clusters:
        print(f"Not enough samples ({n_samples}) for {n_clusters} clusters. Skipping clustering.")
        return None, None, None
    
    # Normalize features (important for KMeans!)
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    
    # Perform clustering
    kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    labels = kmeans.fit_predict(X_scaled)
    
    print(f"Clustering performed on {len(feature_cols)} features (excluding: {excluded_cols})")
    
    return labels, scaler, feature_cols


if __name__ == "__main__":
    exporter = DataExporter()
    
    print("=" * 60)
    print("SURVEY DATA ANALYSIS")
    print("=" * 60)
    
    # Get stats
    stats = exporter.get_survey_statistics(survey_id=1)
    print("\nStatistics for survey 1:")
    print(f"  Total responses: {stats['total_responses']}")
    print(f"  Unique users: {stats['unique_users']}")
    print(f"  By group: {stats['group_counts']}")
    
    # Export to DataFrame
    print("\nExporting responses to DataFrame...")
    df = exporter.export_features_matrix(survey_id=1)
    print(f"\nDataFrame shape: {df.shape}")
    print("\nDataFrame preview:")
    print(df.head())
    
    # Encode answers
    if not df.empty:
        print("\nEncoding answers...")
        df_encoded, encoders = exporter.encode_answers(df)
        print("Encoded DataFrame:")
        print(df_encoded.head())
        
        # Clustering
        print("\nClustering users with KMeans...")
        clusters, scaler, feature_cols = cluster_users(df_encoded, n_clusters=2, exclude_latency=True)
        if clusters is not None:
            df_encoded['cluster'] = clusters
            print("Users by cluster:")
            print(df_encoded[['user_id', 'group', 'cluster']])
            
            # Show cluster statistics
            print("\nCluster distribution:")
            for cluster_id in sorted(df_encoded['cluster'].unique()):
                cluster_data = df_encoded[df_encoded['cluster'] == cluster_id]
                group_dist = cluster_data['group'].value_counts().to_dict()
                print(f"  Cluster {cluster_id}: {len(cluster_data)} users - {group_dist}")
        else:
            print("Clustering skipped (insufficient data)")
    
    # Export to CSV
    print("\nExporting to CSV...")
    exporter.export_to_csv('survey_responses.csv', survey_id=1)
    
    # Export to Excel
    print("\n" + "=" * 60)
    print("Exporting to Excel...")
    exporter.export_to_excel('survey_responses.xlsx', survey_id=1)
    print("\n✅ Done! Check survey_responses.xlsx")
