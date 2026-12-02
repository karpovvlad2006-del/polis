"""Граф знаний 8 класса. Он же — карта города ПОЛИС.
Один объект обслуживает игру, аналитику пробелов и отчёт родителю."""
from __future__ import annotations

import networkx as nx
import pandas as pd

# x, y — позиция на изометрической сетке; h — высота здания (вес навыка)
NODES: list[dict] = [
    # --- Алгебра: Макарычев, 8 класс ---
    {"id": "rat_frac",     "title": "Рациональные дроби",   "subject": "Алгебра",   "chapter": "Макарычев, гл. 1", "building": "Водовод",   "x": 0, "y": 4, "h": 1.0},
    {"id": "frac_ops",     "title": "Действия с дробями",   "subject": "Алгебра",   "chapter": "Макарычев, гл. 1", "building": "Насосная",  "x": 1, "y": 4, "h": 1.2},
    {"id": "quad_roots",   "title": "Квадратные корни",     "subject": "Алгебра",   "chapter": "Макарычев, гл. 2", "building": "Опора",     "x": 2, "y": 4, "h": 1.5},
    {"id": "quad_eq",      "title": "Квадратные уравнения", "subject": "Алгебра",   "chapter": "Макарычев, гл. 3", "building": "Мост",      "x": 3, "y": 4, "h": 2.0},
    {"id": "discriminant", "title": "Дискриминант",         "subject": "Алгебра",   "chapter": "Макарычев, гл. 3", "building": "Ферма",     "x": 3, "y": 3, "h": 1.4},
    {"id": "vieta",        "title": "Теорема Виета",        "subject": "Алгебра",   "chapter": "Макарычев, гл. 3", "building": "Арка",      "x": 4, "y": 3, "h": 1.3},
    {"id": "ineq",         "title": "Неравенства",          "subject": "Алгебра",   "chapter": "Макарычев, гл. 4", "building": "Шлюз",      "x": 4, "y": 4, "h": 1.6},
    {"id": "int_pow",      "title": "Степень с целым пок.", "subject": "Алгебра",   "chapter": "Макарычев, гл. 5", "building": "Башня",     "x": 2, "y": 5, "h": 1.8},
    # --- Геометрия: Атанасян, 8 класс ---
    {"id": "quad_fig",     "title": "Четырёхугольники",     "subject": "Геометрия", "chapter": "Атанасян, гл. 4",  "building": "Квартал",   "x": 4, "y": 0, "h": 1.2},
    {"id": "area",         "title": "Площадь фигур",        "subject": "Геометрия", "chapter": "Атанасян, гл. 5",  "building": "Площадь",   "x": 5, "y": 0, "h": 1.1},
    {"id": "pythagoras",   "title": "Теорема Пифагора",     "subject": "Геометрия", "chapter": "Атанасян, гл. 5",  "building": "Купол",     "x": 5, "y": 1, "h": 2.0},
    {"id": "similar",      "title": "Подобие треугольников","subject": "Геометрия", "chapter": "Атанасян, гл. 6",  "building": "Обсерватория", "x": 6, "y": 1, "h": 1.7},
    {"id": "circle",       "title": "Окружность",           "subject": "Геометрия", "chapter": "Атанасян, гл. 7",  "building": "Ротонда",   "x": 6, "y": 2, "h": 1.5},
]

EDGES: list[tuple[str, str]] = [
    ("rat_frac", "frac_ops"), ("frac_ops", "quad_roots"), ("quad_roots", "quad_eq"),
    ("quad_eq", "discriminant"), ("discriminant", "vieta"), ("quad_eq", "ineq"),
    ("quad_roots", "int_pow"), ("quad_fig", "area"), ("area", "pythagoras"),
    ("pythagoras", "similar"), ("similar", "circle"), ("area", "circle"),
]

BY_ID = {n["id"]: n for n in NODES}


def graph() -> nx.DiGraph:
    g = nx.DiGraph()
    g.add_nodes_from(n["id"] for n in NODES)
    g.add_edges_from(EDGES)
    return g


def topo_order() -> list[str]:
    return list(nx.topological_sort(graph()))


def prereqs(node_id: str) -> list[str]:
    return [BY_ID[p]["title"] for p in graph().predecessors(node_id)]


def as_dataframe() -> pd.DataFrame:
    g = graph()
    return pd.DataFrame([{
        "Навык": n["title"],
        "Раздел": n["subject"],
        "Источник": n["chapter"],
        "Объект города": n["building"],
        "Требует освоить": ", ".join(prereqs(n["id"])) or "—",
        "Открывает": len(list(g.successors(n["id"]))),
    } for n in NODES])