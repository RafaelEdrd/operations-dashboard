"""Semantica fina de SLA e da distincao coorte/resolucao, com dados controlados.

Os demais testes exercitam agregados sobre dados sinteticos. Aqui cada ticket e
inserido de proposito para fixar as regras que o README promete.
"""
from datetime import UTC, datetime, timedelta

import pytest
from app import metrics
from app.db import database
from app.seed import ensure_schema

AGORA = datetime.now(UTC)


def _iso(dt):
    return dt.isoformat() if dt else None


def _ticket(conn, tid, *, opened, due=None, first_response=None, resolved_at=None,
            status='open', queue='support', assignee='ana'):
    conn.execute(
        '''INSERT INTO tickets
           (id, opened_at, first_response_at, resolved_at, due_at, status, queue, assignee)
           VALUES (?,?,?,?,?,?,?,?)''',
        (tid, _iso(opened), _iso(first_response), _iso(resolved_at), _iso(due),
         status, queue, assignee))


@pytest.fixture
def conn(tmp_path):
    with database(tmp_path / 'sla.sqlite', readonly=False) as c:
        ensure_schema(c)
        yield c


def test_sla_elegibilidade_e_falhas(conn):
    # T1: respondeu dentro do prazo -> elegivel e dentro do SLA
    _ticket(conn, 'T1', opened=AGORA - timedelta(days=3),
            due=AGORA - timedelta(days=3) + timedelta(hours=2),
            first_response=AGORA - timedelta(days=3) + timedelta(hours=1))
    # T2: respondeu depois do prazo -> elegivel, falha
    _ticket(conn, 'T2', opened=AGORA - timedelta(days=3),
            due=AGORA - timedelta(days=3) + timedelta(hours=1),
            first_response=AGORA - timedelta(days=3) + timedelta(hours=3))
    # T3: sem resposta e prazo ja vencido -> elegivel, falha
    _ticket(conn, 'T3', opened=AGORA - timedelta(days=2), due=AGORA - timedelta(days=1))
    # T4: sem resposta mas prazo ainda no futuro -> fora do denominador
    _ticket(conn, 'T4', opened=AGORA - timedelta(hours=2), due=AGORA + timedelta(hours=5))
    # T5: respondeu mas sem prazo definido -> fora do denominador
    _ticket(conn, 'T5', opened=AGORA - timedelta(days=2),
            first_response=AGORA - timedelta(days=2) + timedelta(hours=1))
    conn.commit()

    inicio = (AGORA - timedelta(days=5)).date()
    fim = AGORA.date()
    totais = metrics.overview(conn, inicio, fim, None)['totals']

    assert totais['tickets'] == 5
    assert totais['eligible_sla'] == 3, 'T1, T2 e T3 contam no denominador'
    assert totais['within_sla'] == 1, 'apenas T1 respondeu dentro do prazo'
    assert totais['missing_response'] == 2, 'T3 e T4 sem primeira resposta'
    assert totais['sla_percent'] == 33.3


def test_sla_percent_nulo_quando_ninguem_elegivel(conn):
    _ticket(conn, 'A', opened=AGORA - timedelta(hours=2), due=AGORA + timedelta(hours=5))
    _ticket(conn, 'B', opened=AGORA - timedelta(days=1),
            first_response=AGORA - timedelta(days=1) + timedelta(hours=1))
    conn.commit()
    totais = metrics.overview(conn, (AGORA - timedelta(days=5)).date(), AGORA.date(), None)['totals']
    assert totais['eligible_sla'] == 0
    assert totais['sla_percent'] is None, 'sem denominador, nao inventar 0 ou 100'


def test_serie_de_resolucao_independe_da_coorte_de_criacao(conn):
    # aberto e resolvido dentro do periodo
    _ticket(conn, 'DENTRO', opened=AGORA - timedelta(days=2),
            resolved_at=AGORA - timedelta(days=1), status='resolved')
    # aberto ANTES do periodo, resolvido dentro dele
    _ticket(conn, 'ANTES', opened=AGORA - timedelta(days=10),
            resolved_at=AGORA - timedelta(days=2), status='resolved')
    conn.commit()
    inicio = (AGORA - timedelta(days=5)).date()
    dados = metrics.overview(conn, inicio, AGORA.date(), None)

    assert dados['totals']['tickets'] == 1, 'coorte conta so quem foi aberto no periodo'
    assert sum(dia['resolved'] for dia in dados['daily']) == 2, 'resolucao conta os dois'
