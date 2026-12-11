import pandas as pd
from datetime import datetime, timedelta
import streamlit as st
from tests_periodicity import normas_do_teste
from data_processing.indicadores import testes_atrasados

def styled_tests_need_to_do(dataframe):
    hoje = pd.Timestamp.now(tz='America/Sao_Paulo').tz_localize(None)
    mes_atual = hoje.to_period('M')
    esperada = 'Data de realização esperada'
    ultima = 'Data da última realização'

    all_tests = dataframe.copy()

    # Os atrasados entram só quando o mês exibido é o atual (ou está vazio).
    # Eles não alteram os indicadores, apenas a tabela.
    datas = pd.to_datetime(dataframe.get('Data da próxima realização'))
    if dataframe.empty or (datas.dt.to_period('M') == mes_atual).any():
        atrasados = testes_atrasados()
        if not atrasados.empty:
            ausentes = st.session_state.get('_materiais_ausentes', [])
            atrasados = atrasados.assign(**{
                'Sem material': atrasados['Nome'].map(
                    lambda n: any(m in str(n) for m in ausentes))
            })
            if all_tests.empty:
                all_tests = atrasados
            else:
                all_tests = pd.concat(
                    [all_tests, atrasados], ignore_index=True
                ).drop_duplicates(subset=['Equipamento', 'Nome'])

    if all_tests.empty:
        st.success('Todos os testes realizados!')
        return

    all_tests = all_tests.reset_index(drop=True)
    all_tests[esperada] = pd.to_datetime(all_tests['Data da próxima realização'])
    all_tests[ultima] = pd.to_datetime(
        all_tests['Última realização']
    ).dt.strftime('%d/%m/%Y').fillna('—')
    all_tests['Sem material'] = all_tests['Sem material'].astype(bool)
    all_tests['not_done'] = all_tests['not_done'].astype(bool)
    all_tests.sort_values(by=['Sem material', esperada], inplace=True)

    # feito: registrado no mês exibido ou depois dele
    feito = ~all_tests['not_done'] | (
        pd.to_datetime(all_tests['Última realização']).dt.to_period('M')
        >= all_tests[esperada].dt.to_period('M'))

    def colorir(coluna):
        cores = []
        for indice, data in coluna.items():
            cor = ''
            if feito[indice]:
                cor = 'background-color: #8ce99a; color: black'
            elif pd.notna(data):
                if data.to_period('M') < mes_atual:
                    cor = 'background-color: #ff6b6b; color: black'
                elif data.to_period('M') == mes_atual:
                    cor = 'background-color: #ffe066; color: black'
            cores.append(cor)
        return cores

    all_tests['Normas'] = [
        normas_do_teste(equipamento, nome)
        for equipamento, nome in zip(all_tests['Equipamento'], all_tests['Nome'])
    ]

    tabela = all_tests[
        ['Equipamento', 'Nome', 'Normas', esperada, ultima, 'Sem material']
    ]
    escolhidas = st.multiselect(
        'Filtrar por norma',
        ['ANSN 3.05', 'RDC 38', 'IN 93', 'Sem norma'],
        placeholder='Todas as normas',
        key='filtro_normas'
    )
    if escolhidas:
        # mostra o teste se ele tiver qualquer uma das normas escolhidas
        mostrar = tabela['Normas'].map(
            lambda normas: bool(set(normas or ['Sem norma']) & set(escolhidas)))
        tabela = tabela[mostrar]

    estilo = tabela.style.apply(colorir, subset=[esperada])
    estilo.format({esperada: '{:%d/%m/%Y}'}, na_rep='—')

    st.dataframe(
        estilo,
        hide_index=True,
        use_container_width=True,
        column_config={'Normas': st.column_config.ListColumn('Normas')}
    )

    if feito.all():
        st.success('Todos os testes realizados!')


class StylizedTable:
    def __init__(self, table: pd.DataFrame) -> None:
        self.table = table
        
class StylizedCQ(StylizedTable):
    def __init__(self, table: pd.DataFrame) -> None:
        super().__init__(table)
        
    def stylized_testes(self):
        # Get the current date and time
        current_datetime = datetime.now()
        self.table['due_diff'] = self.table['Data de realização'] - current_datetime
        self.table.sort_values(by=['Arquivado', 'due_diff'], inplace=True, ascending=[True, True])
        self.table.drop(columns='due_diff', inplace=True)
        
        def highlight_expired_dates(row):
            
            if row['Data de realização'] - current_datetime >= timedelta(days=-30) and row['Data de realização'] - current_datetime <= timedelta(days=0) and row['Arquivado'] == False:
                return ['background-color: #FFD700'] * len(row)
            elif row['Data de realização'] - current_datetime <= timedelta(days=-30) and row['Arquivado'] == False:
                return ['background-color: #FFA07A'] * len(row)
            elif row['Data de realização'] - current_datetime > timedelta(days=0) or row['Arquivado'] == True:
                return ['background-color: #90EE90'] * len(row)
        
        self.table = self.table.style.apply(highlight_expired_dates, axis=1)
        self.table = self.table.format({
            'Data de realização': '{:%d/%m/%Y}'
        })
        
        return self.table

def stylized_table(table: pd.DataFrame):   
    tableviz_bi = table.copy()[['Data', 
                                'Ano',
                                'Mês', 
                                'Código ID do Paciente', 
                                'Número do Prontuário',
                                'Número da Solicitação do Exame',
                                'Idade do paciente',
                                'Sexo',
                                'Nome da sala',
                                'Peso (kg)',
                                'Atividade Administrada',  
                                'Atividade específica (mCi/kg)', 
                                'Dose (mSv)']]
    tableviz_bi['Data'] = tableviz_bi['Data'].dt.strftime('%d/%m/%Y')
    tableviz_bi['Ano'] = tableviz_bi['Ano'].astype(str)
    tableviz_bi['Código ID do Paciente'] = tableviz_bi['Código ID do Paciente'].astype(str)
    tableviz_bi.rename(columns={
        'Peso (kg)': 'Peso',
        'Atividade específica (mCi/kg)': 'Atividade Específica',
        'Dose (mSv)': 'Dose'
    }, inplace=True)
    
    tableviz_bi = tableviz_bi.style.format({
        'Atividade Administrada': '{:.2f} mCi',
        'Atividade Específica': '{:.2f} mCi/kg',
        'Peso': '{:.2f} kg',
        'Dose': '{:.2f} mSv'
    }, decimal=',')
    
    return tableviz_bi

def stylized_statistics(table: pd.DataFrame):
    descritive_statistics = table.copy()
    descritive_statistics = descritive_statistics[['Idade do paciente', 
                                                   'Peso (kg)', 
                                                   'Atividade Administrada', 
                                                   'Atividade específica (mCi/kg)', 
                                                   'Dose (mSv)']]
    descritive_statistics.rename(columns={
        'Peso (kg)': 'Peso',
        'Atividade específica (mCi/kg)': 'Atividade Específica',
        'Dose (mSv)': 'Dose'
    }, inplace=True)
    descritive_statistics.dropna(inplace=True)
    descritive_statistics = descritive_statistics.describe().rename(
        index={'count': 'Contagem', 
               'mean': 'Média', 
               'std': 'Desvio Padrão', 
               'min': 'Mínimo', 
               '25%': '1º Quartil', 
               '50%': 'Mediana', 
               '75%': '3º Quartil', 
               'max': 'Máximo'}
    )
    s_statistics = descritive_statistics.iloc[1:,:].style.format(
        {
            'Idade do paciente': '{:.0f}',
            'Peso': '{:.2f} kg',
            'Atividade Administrada': '{:.2f} mCi',
            'Atividade Específica': '{:.2f} mCi/kg',
            'Dose': '{:.2f} mSv'
        }, decimal=','
    )
    
    s_statistics.apply(lambda x: ['color: #3FA63C' if (x.name in ['Mediana', '3º Quartil'] and col in ['Atividade Administrada', 'Atividade Específica']) else '' for col in x.index], axis=1)
    s_statistics.set_table_styles([{
        'selector': 'td,th',
        'props': 'text-align: center;'
    }], overwrite=False)

    return s_statistics

def stylized_correlation(table: pd.DataFrame):
    s_correlation = table.copy().rename(columns={
        'Peso (kg)': 'Peso',
        'Atividade específica (mCi/kg)': 'Atividade Específica',
        'Dose (mSv)': 'Dose'
    })
    
    s_correlation = s_correlation.corr().style.background_gradient(cmap='Greens', axis=None).format("{:.2f}")
    
    return s_correlation
