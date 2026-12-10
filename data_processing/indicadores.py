from datetime import date, timedelta

import pandas as pd
import pymongo
from pymongo.collection import Collection
import streamlit as st

# tempo máximo que os dados ficam em cache
TTL = timedelta(minutes=1)


@st.cache_data(ttl=TTL, show_spinner='Obtendo os dados...')
def _buscar_previstos(_collection: Collection, query: dict) -> pd.DataFrame:
    tests_to_due = _collection.find(
        query,
        {'_id': 0,
         'Equipamento': 1,
         'Nome': 1,
         'Data da próxima realização': 1}
    ).sort('Data da próxima realização', pymongo.DESCENDING)

    df_tests_to_due = pd.DataFrame(list(tests_to_due))

    if df_tests_to_due.empty:
        return pd.DataFrame(
            columns=['Equipamento', 'Nome', 'Data da próxima realização',
                     'Última realização']
        )

    df_tests_to_due.drop_duplicates(
        subset=['Equipamento', 'Nome'],
        keep='first',
        inplace=True
    )

    # última realização de cada teste, em qualquer mês
    ultimas = ultimos_testes(_collection)[
        ['Equipamento', 'Nome', 'Data de realização']
    ].rename(columns={'Data de realização': 'Última realização'})

    return df_tests_to_due.merge(
        ultimas, how='left', on=['Equipamento', 'Nome']
    )


def current_month_due(_collection: Collection, query: dict) -> pd.DataFrame:
    # guarda a coleção para a tabela conseguir listar os atrasados
    st.session_state['_colecao_testes'] = _collection
    return _buscar_previstos(_collection, query)


current_month_due.clear = _buscar_previstos.clear


def testes_atrasados() -> pd.DataFrame:
    """Testes que começaram o mês atrasados, já refeitos ou não."""
    colecao = st.session_state.get('_colecao_testes')
    chave = ['Equipamento', 'Nome']
    colunas = chave + ['Data da próxima realização', 'Última realização',
                       'not_done']

    if colecao is None:
        return pd.DataFrame(columns=colunas)

    df = historico_testes(colecao)
    inicio_mes = pd.Timestamp.now(tz='America/Sao_Paulo').tz_localize(
        None).normalize().replace(day=1)
    neste_mes = df['Data de realização'] >= inicio_mes

    # situação de cada teste na virada do mês
    antes = df[~neste_mes].drop_duplicates(subset=chave)
    antes = antes[antes['Data da próxima realização'] < inicio_mes]

    feitos = df[neste_mes].drop_duplicates(subset=chave)
    feitos = feitos[chave + ['Data de realização']].rename(
        columns={'Data de realização': 'Feito agora'})

    res = antes.merge(feitos, how='left', on=chave)
    res['not_done'] = res['Feito agora'].isna()
    res['Última realização'] = res['Feito agora'].fillna(
        res['Data de realização'])

    return res[colunas]


@st.cache_data(ttl=TTL, show_spinner='Obtendo os dados...')
def historico_testes(_collection: Collection) -> pd.DataFrame:
    """Todos os registros, do mais recente para o mais antigo."""
    colunas = [
        'Equipamento',
        'Nome',
        'Data de realização',
        'Data da próxima realização',
        'Arquivado'
    ]
    registros = _collection.find({}, {'_id': 0, **{c: 1 for c in colunas}})
    df = pd.DataFrame(list(registros), columns=colunas)

    for coluna in ['Data de realização', 'Data da próxima realização']:
        df[coluna] = pd.to_datetime(df[coluna].map(_para_data))

    return df.sort_values('Data de realização', ascending=False,
                          na_position='last')


@st.cache_data(ttl=TTL, show_spinner='Obtendo os dados...')
def current_month_done(_collection: Collection, query: dict) -> pd.DataFrame:
    tests_now = _collection.find(
        query,
        {'_id': 0, 'Data da próxima realização': 0}
    ).sort('Data de realização', pymongo.DESCENDING)

    df_tests_now = pd.DataFrame(list(tests_now))

    if df_tests_now.empty:
        return pd.DataFrame(
            columns=[
                'Equipamento',
                'Nome',
                'Data de realização',
                'Arquivado'
            ]
        )

    df_tests_now.drop_duplicates(
        subset=['Equipamento', 'Nome'],
        keep='first',
        inplace=True
    )

    return df_tests_now


@st.cache_data(ttl=TTL, show_spinner='Processando os dados...')
def get_tests_need_to_do(
    df_tests_to_due: pd.DataFrame,
    df_tests_now: pd.DataFrame
) -> pd.DataFrame:

    if df_tests_to_due.empty:
        return pd.DataFrame(columns=[
            'Equipamento',
            'Nome',
            'Data da próxima realização',
            'Data de realização',
            'Arquivado',
            'not_done'
        ])

    # LEFT JOIN para manter todos os testes previstos
    df = pd.merge(
        df_tests_to_due,
        df_tests_now,
        how='left',
        on=['Equipamento', 'Nome']
    )

    if 'Data de realização' not in df.columns:
        df['Data de realização'] = pd.NaT

    if 'Arquivado' not in df.columns:
        df['Arquivado'] = False

    # Vale para qualquer periodicidade, inclusive Semanal e Quadrienal,
    # que antes eram descartadas da lista.
    df['not_done'] = df['Data de realização'].isna()

    return df


def _para_data(valor) -> pd.Timestamp:
    """Converte datas salvas como data ou texto (AAAA-MM-DD ou DD/MM/AAAA)."""
    if isinstance(valor, str):
        iso = valor[:4].isdigit()
        data = pd.to_datetime(valor, dayfirst=not iso, errors='coerce')
    elif isinstance(valor, date):
        data = pd.Timestamp(valor)
    else:
        return pd.NaT

    if pd.notna(data) and data.tzinfo is not None:
        data = data.tz_localize(None)

    return data


@st.cache_data(ttl=TTL, show_spinner='Obtendo os dados...')
def ultimos_testes(_collection: Collection) -> pd.DataFrame:
    """Último registro de cada teste de cada equipamento."""
    return (
        historico_testes(_collection)
        .drop_duplicates(subset=['Equipamento', 'Nome'], keep='first')
        .reset_index(drop=True)
    )


ATRASADO = 'Atrasado'
FAZER = 'Fazer neste mês'
FEITO = 'Feito neste mês'
EM_DIA = 'Em dia'
SEM_DATA = 'Sem data prevista'

CORES = {
    ATRASADO: 'background-color: #ff6b6b; color: black',
    FAZER: 'background-color: #ffe066; color: black',
    FEITO: 'background-color: #b2f2bb; color: black',
}


def classificar(df: pd.DataFrame, hoje: pd.Timestamp = None) -> pd.DataFrame:
    if hoje is None:
        hoje = pd.Timestamp.now(tz='America/Sao_Paulo').tz_localize(None)

    mes_atual = hoje.to_period('M')

    def situacao(linha):
        proxima = linha['Data da próxima realização']
        feita = linha['Data de realização']

        if pd.notna(proxima) and proxima.to_period('M') < mes_atual:
            return ATRASADO
        if pd.notna(proxima) and proxima.to_period('M') == mes_atual:
            return FAZER
        if pd.notna(feita) and feita.to_period('M') == mes_atual:
            return FEITO
        if pd.isna(proxima):
            return SEM_DATA
        return EM_DIA

    df = df.copy()
    df['Situação'] = [situacao(linha) for _, linha in df.iterrows()]

    ordem = {ATRASADO: 0, FAZER: 1, FEITO: 2, EM_DIA: 3, SEM_DATA: 4}
    return df.sort_values(
        ['Situação', 'Data da próxima realização'],
        key=lambda s: s.map(ordem) if s.name == 'Situação' else s
    )


def mostrar_quadro_testes(collection: Collection) -> None:
    """Tabela com atrasados em vermelho e testes do mês em amarelo."""
    st.subheader('Situação dos testes')

    df = ultimos_testes(collection)

    if df.empty:
        st.info('Nenhum teste registrado.')
        return

    df = classificar(df)

    colunas = st.columns(3)
    for coluna, nome in zip(colunas, [ATRASADO, FAZER, FEITO]):
        coluna.metric(nome, int((df['Situação'] == nome).sum()))

    for coluna in ['Data de realização', 'Data da próxima realização']:
        df[coluna] = df[coluna].dt.strftime('%d/%m/%Y').fillna('-')

    def pintar(linha):
        return [CORES.get(linha['Situação'], '')] * len(linha)

    st.dataframe(
        df.style.apply(pintar, axis=1),
        hide_index=True
    )


def clear_indicadores_cache() -> None:
    """Limpa o cache dos indicadores.

    Deve ser chamada sempre que a coleção 'testes' for alterada (arquivar,
    registrar ou remover teste).
    """
    current_month_due.clear()
    current_month_done.clear()
    get_tests_need_to_do.clear()
    ultimos_testes.clear()
    historico_testes.clear()


def check_materials(df_tests_need_to_do: pd.DataFrame) -> pd.DataFrame:

    if df_tests_need_to_do.empty:
        df_tests_need_to_do['Sem material'] = False
        return df_tests_need_to_do

    df_tests_need_to_do['Sem material'] = False

    with st.sidebar:
        st.markdown('Materiais ausentes para realização dos testes:')

        materials = {}
        materials['Ga-67'] = st.toggle('Ga-67', value=True)
        materials['Tl-201'] = st.toggle('Tl-201', value=True)
        materials['I-131'] = st.toggle('I-131', value=False)

    materiais_ausentes = [m for m, ausente in materials.items() if ausente]
    st.session_state['_materiais_ausentes'] = materiais_ausentes

    if materiais_ausentes:
        df_tests_need_to_do['Sem material'] = (
            df_tests_need_to_do['Nome']
            .apply(lambda x: any(m in x for m in materiais_ausentes))
        )

    return df_tests_need_to_do


def calculate_indicadores(df_tests_need_to_do: pd.DataFrame) -> tuple:

    total = df_tests_need_to_do.query(
        '`Sem material` == False'
    ).shape[0]

    if total == 0:
        return (0.0, 0.0, 0)

    total_done = df_tests_need_to_do.query(
        'not_done == False and `Sem material` == False'
    ).shape[0]

    total_to_do = total - total_done

    indicador_realizacao = total_done / total * 100

    total_done_and_archived = df_tests_need_to_do.query(
        'not_done == False and `Sem material` == False and Arquivado == True'
    ).shape[0]

    indicador_arquivado = total_done_and_archived / total * 100

    return (
        indicador_realizacao,
        indicador_arquivado,
        total_to_do
    )
