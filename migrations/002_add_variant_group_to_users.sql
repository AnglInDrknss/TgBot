-- Добавление колонки variant_group в таблицу users для сохранения группы A/B тестирования
-- Migration: 002_add_variant_group_to_users.sql
-- Date: 2026-02-16

ALTER TABLE users ADD COLUMN variant_group VARCHAR(1) CHECK(variant_group IN ('A', 'B'));

-- Комментарий: Эта колонка хранит группу A или B, к которой принадлежит пользователь
-- Значение NULL означает, что группа еще не была назначена
