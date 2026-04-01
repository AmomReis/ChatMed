import os
from io import BytesIO

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import create_engine, text
from supabase import create_client

from chat_bot.auth_supabase import (
    SUPABASE_SERVICE_ROLE_KEY,
    SUPABASE_URL,
    logout,
    require_login,
)
from chat_bot.ui_sidebar import render_sidebar


# --------------------------------------------------
# CONFIG VISUAL
# --------------------------------------------------
st.set_page_config(page_title="Dashboard (Admin)", page_icon="📊", layout="wide")

require_login(required_role="admin")
load_dotenv()


def normalize_env(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip().strip('"').strip("'")


DATABASE_URL = normalize_env(os.getenv("DATABASE_URL"))
PGSSLMODE = normalize_env(os.getenv("PGSSLMODE")) or "require"

if not DATABASE_URL:
    st.error("DATABASE_URL não encontrada no .env.")
    st.stop()

if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
    st.error("SUPABASE_URL ou SUPABASE_SERVICE_ROLE_KEY não encontrados no .env.")
    st.stop()


# --------------------------------------------------
# CSS
# --------------------------------------------------
def load_css(path: str = "styles.css"):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


load_css("styles.css")


# --------------------------------------------------
# CLIENTES
# --------------------------------------------------
@st.cache_resource
def get_engine():
    db_url = DATABASE_URL.replace("postgres://", "postgresql://", 1)
    return create_engine(
        db_url,
        pool_pre_ping=True,
    )


@st.cache_resource
def get_supabase_admin():
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)


# --------------------------------------------------
# HELPERS DE BANCO
# --------------------------------------------------
@st.cache_data
def load_pacientes():
    engine = get_engine()
    return pd.read_sql(
        text(
            """
            SELECT paciente_id, nome_paciente, telegram_chat_id
            FROM pacientes
            WHERE ativo = TRUE
            ORDER BY nome_paciente
            """
        ),
        engine,
    )


@st.cache_data
def load_sessoes(paciente_id: str):
    engine = get_engine()
    return pd.read_sql(
        text(
            """
            SELECT sessao_id, semana, data_coleta
            FROM sessoes
            WHERE paciente_id = :paciente_id
            ORDER BY semana, data_coleta
            """
        ),
        engine,
        params={"paciente_id": paciente_id},
    )


@st.cache_data
def load_escores(paciente_id: str):
    engine = get_engine()
    return pd.read_sql(
        text(
            """
            SELECT
                s.sessao_id,
                s.semana,
                s.data_coleta,
                e.dominio,
                e.escore
            FROM escores e
            JOIN sessoes s ON s.sessao_id = e.sessao_id
            WHERE s.paciente_id = :paciente_id
            ORDER BY s.semana, s.data_coleta, e.dominio
            """
        ),
        engine,
        params={"paciente_id": paciente_id},
    )


@st.cache_data
def load_respostas(sessao_id: str):
    engine = get_engine()
    return pd.read_sql(
        text(
            """
            SELECT
                q.numero_pergunta,
                q.condicao,
                q.texto_pergunta,
                r.resposta_texto
            FROM respostas r
            JOIN perguntas q ON q.pergunta_id = r.pergunta_id
            WHERE r.sessao_id = :sessao_id
            ORDER BY q.numero_pergunta
            """
        ),
        engine,
        params={"sessao_id": sessao_id},
    )


def clear_exports():
    st.session_state.pop("excel_data", None)
    st.session_state.pop("excel_file_name", None)
    st.session_state.pop("excel_ready", None)

    st.session_state.pop("pdf_bytes", None)
    st.session_state.pop("pdf_file_name", None)
    st.session_state.pop("pdf_ready", None)


def clear_cached_data():
    load_pacientes.clear()
    load_sessoes.clear()
    load_escores.clear()
    load_respostas.clear()


def criar_usuario_completo_dashboard(
    *,
    nome: str,
    email: str,
    senha: str,
    role: str,
    telegram_chat_id: int | None = None,
):
    """
    Cria usuário no Auth, profile e, se for paciente, também cria registro em pacientes.
    """
    nome = nome.strip()
    email = email.strip().lower()
    senha = senha.strip()
    role = role.strip().lower()

    if role not in {"admin", "patient"}:
        raise ValueError("Role inválida. Use 'admin' ou 'patient'.")

    sb = get_supabase_admin()

    auth_response = sb.auth.admin.create_user(
        {
            "email": email,
            "password": senha,
            "email_confirm": True,
            "user_metadata": {
                "nome": nome,
                "role": role,
            },
        }
    )

    user = auth_response.user
    if not user:
        raise RuntimeError("Não foi possível criar o usuário no Auth.")

    user_id = user.id

    sb.table("profiles").upsert(
        {
            "id": user_id,
            "nome": nome,
            "role": role,
        }
    ).execute()

    if role == "patient":
        if telegram_chat_id is None:
            raise ValueError("Informe o Telegram Chat ID do paciente.")

        sb.table("pacientes").insert(
            {
                "user_id": user_id,
                "nome_paciente": nome,
                "telegram_chat_id": telegram_chat_id,
                "ativo": True,
                "consentimento": False,
            }
        ).execute()

    return {
        "id": user_id,
        "nome": nome,
        "email": email,
        "role": role,
    }


def classificar_alerta(valor: float):
    if valor < 0.40:
        return "#C62828", "🔴 Baixo"
    if valor < 0.70:
        return "#F9A825", "🟡 Moderado"
    return "#2E7D32", "🟢 Adequado"


def gerar_excel(respostas: pd.DataFrame, escores: pd.DataFrame):
    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        respostas.to_excel(writer, sheet_name="Respostas", index=False)
        escores.to_excel(writer, sheet_name="Evolucao", index=False)
    return output.getvalue()


def gerar_pdf_bytes(nome_paciente, sessao_label, escores_sessao, respostas_df):
    output = BytesIO()
    doc = SimpleDocTemplate(output)
    styles = getSampleStyleSheet()
    story = []

    story.append(
        Paragraph("RELATÓRIO CLÍNICO - ORIENTAÇÃO PROFISSIONAL", styles["Title"])
    )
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

            data_table.append([str(row["dominio"]), f"{score:.2f}", classificacao])
            cores_linhas.append(cor_fundo)

        table = Table(data_table, colWidths=[2 * inch, 1 * inch, 1.5 * inch])

        style = TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#00647D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (1, 1), (-1, -1), "CENTER"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )

        for i, cor in enumerate(cores_linhas):
            style.add("BACKGROUND", (2, i + 1), (2, i + 1), cor)
            style.add("TEXTCOLOR", (2, i + 1), (2, i + 1), colors.white)

        table.setStyle(style)
        story.append(table)

    story.append(Spacer(1, 0.5 * inch))
    story.append(Paragraph("<b>Perguntas e Respostas</b>", styles["Heading2"]))
    story.append(Spacer(1, 0.2 * inch))

    for _, row in respostas_df.iterrows():
        story.append(
            Paragraph(
                f"<b>{int(row['numero_pergunta'])}. {row['texto_pergunta']}</b>",
                styles["Normal"],
            )
        )
        story.append(Paragraph(str(row["resposta_texto"]), styles["Normal"]))
        story.append(Spacer(1, 0.2 * inch))

    doc.build(story)
    output.seek(0)
    return output.getvalue()


# --------------------------------------------------
# FORMULÁRIOS
# --------------------------------------------------
def render_form_novo_paciente(prefixo: str = "main"):
    with st.expander("🩺 Adicionar novo paciente", expanded=False):
        with st.form(f"form_novo_paciente_{prefixo}", clear_on_submit=True):
            nome = st.text_input(
                "Nome completo do paciente",
                key=f"paciente_nome_{prefixo}",
                placeholder="Digite o nome completo",
            )

            email = st.text_input(
                "Email do paciente",
                key=f"paciente_email_{prefixo}",
                placeholder="Digite o email",
            )

            senha = st.text_input(
                "Senha do paciente",
                type="password",
                key=f"paciente_senha_{prefixo}",
                placeholder="Digite a senha",
            )

            telegram_chat_id_txt = st.text_input(
                "Telegram Chat ID",
                key=f"paciente_chat_id_{prefixo}",
                placeholder="Ex.: 123456789",
                help="Necessário porque sua tabela pacientes exige telegram_chat_id.",
            )

            submitted = st.form_submit_button(
                "Salvar paciente",
                use_container_width=True,
            )

            if submitted:
                nome = nome.strip()
                email = email.strip().lower()
                senha = senha.strip()
                telegram_chat_id_txt = telegram_chat_id_txt.strip()

                if not nome:
                    st.warning("Informe o nome do paciente.")
                    return

                if not email:
                    st.warning("Informe o email do paciente.")
                    return

                if not senha:
                    st.warning("Informe a senha do paciente.")
                    return

                if not telegram_chat_id_txt:
                    st.warning("Informe o Telegram Chat ID do paciente.")
                    return

                try:
                    telegram_chat_id = int(telegram_chat_id_txt)
                except ValueError:
                    st.warning("Telegram Chat ID deve ser numérico.")
                    return

                try:
                    resultado = criar_usuario_completo_dashboard(
                        nome=nome,
                        email=email,
                        senha=senha,
                        role="patient",
                        telegram_chat_id=telegram_chat_id,
                    )

                    clear_cached_data()
                    clear_exports()

                    st.success(f"Paciente criado com sucesso! {resultado['nome']}")
                    st.rerun()

                except Exception as e:
                    st.error(f"Erro ao criar paciente: {e}")


def render_form_novo_admin(prefixo: str = "main"):
    with st.expander("🛡️ Adicionar novo admin", expanded=False):
        with st.form(f"form_novo_admin_{prefixo}", clear_on_submit=True):
            nome = st.text_input(
                "Nome completo do admin",
                key=f"admin_nome_{prefixo}",
                placeholder="Digite o nome completo",
            )

            email = st.text_input(
                "Email do admin",
                key=f"admin_email_{prefixo}",
                placeholder="Digite o email",
            )

            senha = st.text_input(
                "Senha do admin",
                type="password",
                key=f"admin_senha_{prefixo}",
                placeholder="Digite a senha",
            )

            submitted = st.form_submit_button(
                "Salvar admin",
                use_container_width=True,
            )

            if submitted:
                nome = nome.strip()
                email = email.strip().lower()
                senha = senha.strip()

                if not nome:
                    st.warning("Informe o nome do admin.")
                    return

                if not email:
                    st.warning("Informe o email do admin.")
                    return

                if not senha:
                    st.warning("Informe a senha do admin.")
                    return

                try:
                    resultado = criar_usuario_completo_dashboard(
                        nome=nome,
                        email=email,
                        senha=senha,
                        role="admin",
                    )

                    clear_cached_data()
                    clear_exports()

                    st.success(f"Admin criado com sucesso! {resultado['nome']}")
                    st.rerun()

                except Exception as e:
                    st.error(f"Erro ao criar admin: {e}")


# --------------------------------------------------
# HEADER
# --------------------------------------------------
st.title("Dashboard Clínico – Orientação Profissional")

col_topo_1, col_topo_2 = st.columns(2)

with col_topo_1:
    render_form_novo_paciente(prefixo="topo_paciente")

with col_topo_2:
    render_form_novo_admin(prefixo="topo_admin")


# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------
render_sidebar(
    user=st.session_state.get("user"),
    authenticated=st.session_state.get("authenticated", True),
    role="admin",
    show_nav=True,
    show_logout=False,
    logout_callback=logout,
)

with st.sidebar:
    st.markdown("---")
    st.header("Ações")

    render_form_novo_paciente(prefixo="sidebar_paciente")
    render_form_novo_admin(prefixo="sidebar_admin")

    st.markdown("---")
    st.header("Filtros")

    pacientes_df = load_pacientes()

    if pacientes_df.empty:
        st.warning("Nenhum paciente cadastrado.")
        st.markdown("---")
        if st.button("🚪 Sair", use_container_width=True):
            logout()
        st.stop()

    paciente_nome = st.selectbox(
        "Selecione o paciente",
        pacientes_df["nome_paciente"].tolist(),
        key="paciente_nome",
    )

    paciente_id = pacientes_df.loc[
        pacientes_df["nome_paciente"] == paciente_nome,
        "paciente_id",
    ].values[0]

    sessoes_df = load_sessoes(paciente_id)

    if sessoes_df.empty:
        st.warning("Paciente sem sessões registradas.")
        st.markdown("---")
        if st.button("🚪 Sair", use_container_width=True):
            logout()
        st.stop()

    sessoes_df = sessoes_df.copy()
    sessoes_df["data_coleta"] = pd.to_datetime(
        sessoes_df["data_coleta"], errors="coerce"
    )

    sessoes_df["label"] = sessoes_df.apply(
        lambda r: (
            f"Sessão {int(r['semana'])}"
            + (
                f" - {r['data_coleta'].strftime('%d/%m/%Y')}"
                if pd.notna(r["data_coleta"])
                else ""
            )
        ),
        axis=1,
    )

    sessao_label = st.selectbox(
        "Selecione a sessão",
        sessoes_df["label"].tolist(),
        key="sessao_label",
    )

    sessao_id = sessoes_df.loc[
        sessoes_df["label"] == sessao_label,
        "sessao_id",
    ].values[0]

    condicoes = ["Linha de base", "Curiosidade", "Controle", "Preocupação"]
    condicao_filtro = st.multiselect(
        "Filtrar por condição",
        condicoes,
        default=condicoes,
        key="condicao_filtro",
    )

    st.markdown("---")
    if st.button("🚪 Sair", use_container_width=True):
        logout()


# --------------------------------------------------
# LIMPAR EXPORTAÇÕES SE FILTROS MUDAREM
# --------------------------------------------------
current_filters = (paciente_nome, str(sessao_id), tuple(condicao_filtro))
if st.session_state.get("last_filters") != current_filters:
    clear_exports()
    st.session_state["last_filters"] = current_filters


# --------------------------------------------------
# LOAD DATA
# --------------------------------------------------
respostas_df = load_respostas(str(sessao_id))
respostas_df = respostas_df[respostas_df["condicao"].isin(condicao_filtro)]

escores_df = load_escores(str(paciente_id))
escores_sessao = escores_df[escores_df["sessao_id"].astype(str) == str(sessao_id)]


# --------------------------------------------------
# HEADER DOS DADOS
# --------------------------------------------------
st.subheader(f"Paciente: {paciente_nome}")
st.caption(sessao_label)


# --------------------------------------------------
# CARD DE ALERTAS
# --------------------------------------------------
st.subheader("Indicadores Clínicos")

if not escores_sessao.empty:
    col1, col2, col3 = st.columns(3)

    for col, dominio in zip(
        [col1, col2, col3],
        ["Curiosidade", "Controle", "Preocupação"],
    ):
        escore = escores_sessao.loc[
            escores_sessao["dominio"] == dominio,
            "escore",
        ]

        if escore.empty:
            col.info(f"Sem dado para {dominio}.")
            continue

        valor = float(escore.values[0])
        cor, status = classificar_alerta(valor)

        col.markdown(
            f"""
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
            """,
            unsafe_allow_html=True,
        )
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
        title="Escores da Sessão",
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
        title="Evolução dos Escores por Sessão",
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
            use_container_width=True,
        )

with col2:
    if st.button("📄 Gerar Relatório PDF", use_container_width=True):
        st.session_state["pdf_bytes"] = gerar_pdf_bytes(
            paciente_nome,
            sessao_label,
            escores_sessao,
            respostas_df,
        )
        st.session_state["pdf_file_name"] = (
            f"relatorio_{paciente_nome.replace(' ', '_')}.pdf"
        )
        st.session_state["pdf_ready"] = True

    if st.session_state.get("pdf_ready"):
        st.success("PDF gerado com sucesso ✅")

    if st.session_state.get("pdf_bytes"):
        st.download_button(
            label="⬇ Baixar PDF",
            data=st.session_state["pdf_bytes"],
            file_name=st.session_state.get("pdf_file_name", "relatorio.pdf"),
            mime="application/pdf",
            use_container_width=True,
        )