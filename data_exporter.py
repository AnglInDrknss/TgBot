"""Экспорт и анализ данных опросов с использованием pandas и scikit-learn."""
import pandas as pd
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker
import os
from dotenv import load_dotenv
from db_models import User, Response, Question, Survey
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.cluster import KMeans
import numpy as np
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
        
        # Получаем статистику
        stats = self.get_survey_statistics(survey_id)
        
        # Создаем DataFrame со статистикой
        stats_data = [
            ['Всего ответов', stats['total_responses']],
            ['Уникальных пользователей', stats['unique_users']],
            ['', ''],
            ['Распределение по группам', 'Количество']
        ]
        for group, count in stats['group_counts'].items():
            stats_data.append([f'Группа {group}', count])
        
        df_stats = pd.DataFrame(stats_data, columns=['Метрика', 'Значение'])
        
        # Создаем DataFrame с A/B сравнением
        if not df_raw.empty and 'group' in df_raw.columns:
            # Сравнение ответов между группами A и B
            ab_comparison = []
            for q_id in sorted(df_raw['question_id'].unique()):
                q_data = df_raw[df_raw['question_id'] == q_id]
                q_text = q_data['question_text'].iloc[0] if not q_data.empty else f'Question {q_id}'
                
                # Получаем ответы по группам
                group_a = q_data[q_data['group'] == 'A']['answer'].tolist()
                group_b = q_data[q_data['group'] == 'B']['answer'].tolist()
                
                # Вычисляем статистику
                try:
                    # Пытаемся преобразовать в числа
                    group_a_num = []
                    group_b_num = []
                    
                    for x in group_a:
                        if x and str(x).strip():
                            try:
                                num = float(str(x).strip())
                                group_a_num.append(num)
                            except ValueError:
                                pass
                    
                    for x in group_b:
                        if x and str(x).strip():
                            try:
                                num = float(str(x).strip())
                                group_b_num.append(num)
                            except ValueError:
                                pass
                    
                    # Определяем, есть ли достаточно числовых данных (>30% от общего количества)
                    a_numeric_ratio = len(group_a_num) / len(group_a) if group_a else 0
                    b_numeric_ratio = len(group_b_num) / len(group_b) if group_b else 0
                    
                    # Считаем данные числовыми только если >30% значений числовые
                    a_is_numeric = a_numeric_ratio > 0.3 and len(group_a_num) >= 2
                    b_is_numeric = b_numeric_ratio > 0.3 and len(group_b_num) >= 2
                    
                    if a_is_numeric and b_is_numeric:
                        # Числовые данные - показываем среднее
                        avg_a = round(np.mean(group_a_num), 2)
                        avg_b = round(np.mean(group_b_num), 2)
                    elif a_is_numeric and not b_is_numeric:
                        # Только A имеет числовые данные
                        avg_a = round(np.mean(group_a_num), 2)
                        if group_b:
                            from collections import Counter
                            counter_b = Counter([str(x) for x in group_b if x])
                            avg_b = ', '.join([f'{k}:{v}' for k, v in counter_b.most_common()]) if counter_b else 'Нет данных'
                        else:
                            avg_b = 'Нет данных'
                    elif not a_is_numeric and b_is_numeric:
                        # Только B имеет числовые данные
                        avg_b = round(np.mean(group_b_num), 2)
                        if group_a:
                            from collections import Counter
                            counter_a = Counter([str(x) for x in group_a if x])
                            avg_a = ', '.join([f'{k}:{v}' for k, v in counter_a.most_common()]) if counter_a else 'Нет данных'
                        else:
                            avg_a = 'Нет данных'
                    else:
                        # Категориальные данные - показываем распределение
                        from collections import Counter
                        
                        # Фильтруем пустые значения
                        filtered_a = [str(x) for x in group_a if x and str(x).strip()]
                        filtered_b = [str(x) for x in group_b if x and str(x).strip()]
                        
                        counter_a = Counter(filtered_a)
                        counter_b = Counter(filtered_b)
                        
                        avg_a = ', '.join([f'{k}:{v}' for k, v in counter_a.most_common()]) if counter_a else 'Нет данных'
                        avg_b = ', '.join([f'{k}:{v}' for k, v in counter_b.most_common()]) if counter_b else 'Нет данных'
                except Exception as e:
                    print(f"Ошибка при обработке вопроса {q_id}: {e}")
                    avg_a = 'Ошибка'
                    avg_b = 'Ошибка'
                
                ab_comparison.append({
                    'ID вопроса': q_id,
                    'Вопрос': q_text[:100] if len(q_text) > 100 else q_text,
                    'Ответов группы A': len(group_a),
                    'Ответов группы B': len(group_b),
                    'Группа A': avg_a,
                    'Группа B': avg_b
                })
            
            df_ab = pd.DataFrame(ab_comparison)
        else:
            df_ab = pd.DataFrame()
        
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
            # Лист 1: Статистика
            df_stats.to_excel(writer, sheet_name='Статистика', index=False)
            
            # Лист 2: A/B сравнение
            if not df_ab.empty:
                df_ab.to_excel(writer, sheet_name='AB_сравнение', index=False)
            
            # Лист 3: Все ответы (детально)
            df_raw.to_excel(writer, sheet_name='Все_ответы', index=False)
            
            # Лист 4: Матрица признаков (пользователи × вопросы)
            if not df_features.empty:
                df_features.to_excel(writer, sheet_name='Матрица_данных', index=False)
            
            # Автоподбор ширины колонок
            for sheet_name in writer.sheets:
                worksheet = writer.sheets[sheet_name]
                for column in worksheet.columns:
                    max_length = 0
                    column_letter = column[0].column_letter
                    for cell in column:
                        try:
                            if len(str(cell.value)) > max_length:
                                max_length = len(str(cell.value))
                        except:
                            pass
                    adjusted_width = min(max_length + 2, 50)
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
