import os
import re
import pandas as pd
import streamlit as st
import plotly.express as px
import psycopg2
from dotenv import load_dotenv
from io import BytesIO
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.lib.units import inch
from chat_bot.auth_supabase import require_login, logout

# --------------------------------------------------
# CONFIG VISUAL
# --------------------------------------------------
st.set_page_config(page_title="Dashboard (Admin)", page_icon="📊", layout="wide")

require_login(required_role="admin") # CAMADA DE PROTECAO PARA AUTENTICACAO

def load_css(path="styles.css"):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

load_css("styles.css")

st.title("Dashboard Clínico – Orientação Profissional")

# --------------------------------------------------
# DB CONNECTION (POSTGRES / RENDER)
# --------------------------------------------------
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
PGSSLMODE = os.getenv("PGSSLMODE", "require")  # Render geralmente precisa "require"

if not DATABASE_URL:
    st.error("DATABASE_URL não encontrada no .env. Crie o .env e preencha DATABASE_URL.")
    st.stop()

def get_conn():
    # sslmode=require deixa a conexão mais compatível com Render
    return psycopg2.connect(DATABASE_URL, sslmode=PGSSLMODE)

# --------------------------------------------------
# LOADERS
# --------------------------------------------------
@st.cache_data
def load_pacientes():
    conn = get_conn()
    try:
        df = pd.read_sql(
            """
            SELECT paciente_id, nome_paciente
            FROM pacientes
            WHERE ativo = TRUE
            ORDER BY nome_paciente
            """,
            conn,
        )
        return df
    finally:
        conn.close()

@st.cache_data
def load_sessoes(paciente_id):
    conn = get_conn()
    try:
        df = pd.read_sql(
            """
            SELECT sessao_id, semana, data_coleta
            FROM sessoes
            WHERE paciente_id = %s
            ORDER BY semana
            """,
            conn,
            params=[paciente_id],
        )
        return df
    finally:
        conn.close()

@st.cache_data
def load_escores(paciente_id):
    conn = get_conn()
    try:
        df = pd.read_sql(
            """
            SELECT s.semana,
                   s.data_coleta,
                   e.dominio,
                   e.escore
            FROM escores e
            JOIN sessoes s ON s.sessao_id = e.sessao_id
            WHERE s.paciente_id = %s
            ORDER BY s.semana
            """,
            conn,
            params=[paciente_id],
        )
        return df
    finally:
        conn.close()

@st.cache_data
def load_respostas(sessao_id):
    conn = get_conn()
    try:
        df = pd.read_sql(
            """
            SELECT q.numero_pergunta,
                   q.condicao,
                   q.texto_pergunta,
                   r.resposta_texto
            FROM respostas r
            JOIN perguntas q ON q.pergunta_id = r.pergunta_id
            WHERE r.sessao_id = %s
            ORDER BY q.numero_pergunta
            """,
            conn,
            params=[sessao_id],
        )
        return df
    finally:
        conn.close()

# --------------------------------------------------
# FUNÇÃO: limpar exportações quando filtros mudarem
# --------------------------------------------------
def clear_exports():
    st.session_state.pop("excel_data", None)
    st.session_state.pop("excel_file_name", None)
    st.session_state.pop("excel_ready", None)

    st.session_state.pop("pdf_bytes", None)
    st.session_state.pop("pdf_file_name", None)
    st.session_state.pop("pdf_ready", None)

# ==========================================================
# SIDEBAR (ADMIN) COMPLETO
# - Menu (usuário + navegação)
# - Filtros (paciente, sessão, condição)
# - Sair (fica nos filtros, pra não duplicar)
# ==========================================================

from chat_bot.ui_sidebar import render_sidebar
from chat_bot.auth_supabase import logout

# 1) Renderiza o "menu padrão" do seu app (compartilhado)
render_sidebar(
    user=st.session_state.get("user"),
    authenticated=st.session_state.get("authenticated", True),
    role="admin",
    show_nav=True,
    show_logout=False,      # IMPORTANTe: evita duplicar o botão "Sair"
    logout_callback=logout, # pode passar, mas não será usado aqui
)

# 2) Renderiza os filtros do ADMIN logo abaixo
with st.sidebar:
    st.markdown("---")
    st.header("Filtros")

    pacientes_df = load_pacientes()
    if pacientes_df.empty:
        st.warning("Nenhum paciente cadastrado.")
        st.stop()

    paciente_nome = st.selectbox(
        "Selecione o paciente",
        pacientes_df["nome_paciente"].tolist(),
        key="paciente_nome"
    )

    paciente_id = pacientes_df.loc[
        pacientes_df["nome_paciente"] == paciente_nome,
        "paciente_id"
    ].values[0]

    sessoes_df = load_sessoes(paciente_id)
    if sessoes_df.empty:
        st.warning("Paciente sem sessões registradas.")
        st.stop()

    # "Semana" -> "Sessão" no label
    sessoes_df = sessoes_df.copy()
    sessoes_df["label"] = sessoes_df.apply(
        lambda r: f"Sessão {r['semana']} - {pd.to_datetime(r['data_coleta']).strftime('%d/%m/%Y')}",
        axis=1
    )

    sessao_label = st.selectbox(
        "Selecione a sessão",
        sessoes_df["label"].tolist(),
        key="sessao_label"
    )

    sessao_id = sessoes_df.loc[
        sessoes_df["label"] == sessao_label,
        "sessao_id"
    ].values[0]

    condicoes = ["Linha de base", "Curiosidade", "Controle", "Preocupação"]
    condicao_filtro = st.multiselect(
        "Filtrar por condição",
        condicoes,
        default=condicoes,
        key="condicao_filtro"
    )

    st.markdown("---")
    if st.button("🚪 Sair", use_container_width=True):
        logout()
        st.session_state.authenticated = False
        st.session_state.user = None
        st.rerun()

# Agora, no restante do admin.py, você usa normalmente:
# - paciente_id
# - sessao_id
# - condicao_filtro
# --------------------------------------------------
# LIMPAR EXPORTAÇÕES SE FILTROS MUDAREM
# --------------------------------------------------
current_filters = (paciente_nome, sessao_id, tuple(condicao_filtro))
if st.session_state.get("last_filters") != current_filters:
    clear_exports()
    st.session_state["last_filters"] = current_filters

# --------------------------------------------------
# LOAD DATA FOR SCREEN
# --------------------------------------------------
respostas_df = load_respostas(sessao_id)
respostas_df = respostas_df[respostas_df["condicao"].isin(condicao_filtro)]

escores_df = load_escores(paciente_id)

match_num = re.search(r"\d+", sessao_label)
semana_atual = int(match_num.group()) if match_num else None
escores_sessao = escores_df[escores_df["semana"] == semana_atual] if semana_atual is not None else escores_df.iloc[0:0]

# --------------------------------------------------
# HEADER
# --------------------------------------------------
st.subheader(f"Paciente: {paciente_nome}")
st.caption(sessao_label)

# --------------------------------------------------
# CARD DE ALERTAS
# --------------------------------------------------
def classificar_alerta(valor):
    if valor < 0.40:
        return "#C62828", "🔴 Baixo"
    elif valor < 0.70:
        return "#F9A825", "🟡 Moderado"
    else:
        return "#2E7D32", "🟢 Adequado"

st.subheader("Indicadores Clínicos")

if not escores_sessao.empty:
    col1, col2, col3 = st.columns(3)

    for col, dominio in zip([col1, col2, col3], ["Curiosidade", "Controle", "Preocupação"]):
        escore = escores_sessao.loc[
            escores_sessao["dominio"] == dominio, "escore"
        ]

        if escore.empty:
            continue

        valor = float(escore.values[0])
        cor, status = classificar_alerta(valor)

        col.markdown(f"""
        <div style="
            padding:20px;
            border-radius:12px;
            background-color:{cor};
            color:white;
            text-align:center;
            font-size:18px;
            box-shadow: 2px 2px 8px rgba(0,0,0,0.2);
        ">
            <b>{dominio}</b><br>
            {valor:.2f}<br>
            {status}
        </div>
        """, unsafe_allow_html=True)
else:
    st.info("Ainda não há dados de escores para exibir nos indicadores desta sessão.")

# --------------------------------------------------
# GRÁFICOS
# --------------------------------------------------
st.subheader("Escores da Sessão Atual")

if not escores_sessao.empty:
    fig = px.bar(
        escores_sessao,
        x="dominio",
        y="escore",
        color="dominio",
        text_auto=True,
        title="Escores da Sessão"
    )
    fig.update_layout(showlegend=False)
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Ainda não há dados para exibir o gráfico de escores da sessão atual.")

st.subheader("Evolução ao Longo do Tempo")

if not escores_df.empty:
    fig = px.line(
        escores_df,
        x="semana",
        y="escore",
        color="dominio",
        markers=True,
        title="Evolução dos Escores por Sessão"
    )
    fig.update_xaxes(title_text="Sessão")
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("Ainda não há dados suficientes para exibir a evolução ao longo do tempo.")

# --------------------------------------------------
# PERGUNTAS E RESPOSTAS
# --------------------------------------------------
st.subheader("Perguntas e Respostas")
st.dataframe(respostas_df, use_container_width=True)

# --------------------------------------------------
# EXPORTAÇÃO
# --------------------------------------------------
st.subheader("Exportação")

col1, col2 = st.columns(2)

def gerar_excel(respostas, escores):
    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        respostas.to_excel(writer, sheet_name="Respostas", index=False)
        escores.to_excel(writer, sheet_name="Evolução", index=False)
    return output.getvalue()

def gerar_pdf_bytes(nome_paciente, sessao_label, escores_sessao, respostas_df):
    output = BytesIO()
    doc = SimpleDocTemplate(output)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("RELATÓRIO CLÍNICO - ORIENTAÇÃO PROFISSIONAL", styles["Title"]))
    story.append(Spacer(1, 0.3 * inch))

    story.append(Paragraph(f"<b>Paciente:</b> {nome_paciente}", styles["Normal"]))
    story.append(Paragraph(f"<b>Sessão:</b> {sessao_label}", styles["Normal"]))
    story.append(Spacer(1, 0.4 * inch))

    story.append(Paragraph("<b>Escores por Domínio</b>", styles["Heading2"]))
    story.append(Spacer(1, 0.2 * inch))

    if not escores_sessao.empty:
        data_table = [["Domínio", "Escore", "Classificação"]]
        cores_linhas = []

        for _, row in escores_sessao.iterrows():
            score = float(row["escore"])

            if score < 0.40:
                classificacao = "Baixo"
                cor_fundo = colors.HexColor("#C62828")
            elif score < 0.70:
                classificacao = "Moderado"
                cor_fundo = colors.HexColor("#F9A825")
            else:
                classificacao = "Adequado"
                cor_fundo = colors.HexColor("#2E7D32")

            data_table.append([row["dominio"], f"{score:.2f}", classificacao])
            cores_linhas.append(cor_fundo)

        table = Table(data_table, colWidths=[2*inch, 1*inch, 1.5*inch])

        style = TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#00647D")),
            ('TEXTCOLOR', (0,0), (-1,0), colors.white),
            ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
            ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
            ('ALIGN', (1,1), (-1,-1), 'CENTER'),
            ('PADDING', (0,0), (-1,-1), 6)
        ])

        for i, cor in enumerate(cores_linhas):
            style.add('BACKGROUND', (2, i+1), (2, i+1), cor)
            style.add('TEXTCOLOR', (2, i+1), (2, i+1), colors.white)

        table.setStyle(style)
        story.append(table)

    story.append(Spacer(1, 0.5 * inch))
    story.append(Paragraph("<b>Perguntas e Respostas</b>", styles["Heading2"]))
    story.append(Spacer(1, 0.2 * inch))

    for _, row in respostas_df.iterrows():
        story.append(Paragraph(f"<b>{int(row['numero_pergunta'])}. {row['texto_pergunta']}</b>", styles["Normal"]))
        story.append(Paragraph(str(row["resposta_texto"]), styles["Normal"]))
        story.append(Spacer(1, 0.2 * inch))

    doc.build(story)
    output.seek(0)
    return output.getvalue()

# ===== EXCEL (2 etapas + aviso) =====
with col1:
    if st.button("📊 Gerar Excel", use_container_width=True):
        st.session_state["excel_data"] = gerar_excel(respostas_df, escores_df)
        st.session_state["excel_file_name"] = f"{paciente_nome}_dados.xlsx"
        st.session_state["excel_ready"] = True

    if st.session_state.get("excel_ready"):
        st.success("Excel gerado com sucesso ✅")

    if st.session_state.get("excel_data"):
        st.download_button(
            label="⬇ Baixar Excel",
            data=st.session_state["excel_data"],
            file_name=st.session_state.get("excel_file_name", "dados.xlsx"),
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )

# ===== PDF (2 etapas + aviso) =====
with col2:
    if st.button("📄 Gerar Relatório PDF", use_container_width=True):
        st.session_state["pdf_bytes"] = gerar_pdf_bytes(paciente_nome, sessao_label, escores_sessao, respostas_df)
        st.session_state["pdf_file_name"] = f"relatorio_{paciente_nome.replace(' ', '_')}.pdf"
        st.session_state["pdf_ready"] = True

    if st.session_state.get("pdf_ready"):
        st.success("PDF gerado com sucesso ✅")

    if st.session_state.get("pdf_bytes"):
        st.download_button(
            label="⬇ Baixar PDF",
            data=st.session_state["pdf_bytes"],
            file_name=st.session_state.get("pdf_file_name", "relatorio.pdf"),
            mime="application/pdf",
            use_container_width=True
        )

