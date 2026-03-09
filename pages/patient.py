import streamlit as st
import pandas as pd

from chat_bot.ui_sidebar import render_sidebar
from chat_bot.auth_supabase import require_login, logout
from chat_bot.supabase_session import get_supabase_authed

# ==========================================================
# CONFIG
# ==========================================================
st.set_page_config(page_title="Área do Paciente", page_icon="🩺", layout="wide")

# ==========================================================
# AUTH (somente paciente)
# ==========================================================
require_login(required_role="patient")

# ==========================================================
# SUPABASE (client autenticado com JWT se access_token existir)
# ==========================================================
if "access_token" not in st.session_state or not st.session_state.get("access_token"):
    st.warning("Sessão sem access_token. Faça login novamente.")
    st.stop()

supabase = get_supabase_authed()

# ==========================================================
# Helpers
# ==========================================================
def get_user_id() -> str | None:
    u = st.session_state.get("user") or {}
    return u.get("id") or u.get("user_id")


def get_paciente_by_user(user_id: str) -> pd.DataFrame:
    resp = (
        supabase.table("pacientes")
        .select("paciente_id, nome_paciente, ativo")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    return pd.DataFrame(resp.data or [])


def load_sessoes_do_paciente(paciente_id: int | str) -> pd.DataFrame:
    resp = (
        supabase.table("sessoes")
        .select("sessao_id, semana, data_coleta, origem")
        .eq("paciente_id", paciente_id)
        .order("semana", desc=False)
        .order("data_coleta", desc=False)
        .execute()
    )
    return pd.DataFrame(resp.data or [])


def load_escores_da_sessao(sessao_id: int | str) -> pd.DataFrame:
    resp = (
        supabase.table("escores")
        .select("dominio, escore")
        .eq("sessao_id", sessao_id)
        .order("dominio", desc=False)
        .execute()
    )
    return pd.DataFrame(resp.data or [])


def load_perguntas_respostas(sessao_id: int | str) -> pd.DataFrame:
    """
    Tenta nested select. Se falhar (relacionamento não reconhecido),
    faz fallback em duas consultas.
    """
    try:
        resp = (
            supabase.table("respostas")
            .select("resposta_texto, data_resposta, pergunta_id, perguntas(numero_pergunta, condicao, texto_pergunta)")
            .eq("sessao_id", sessao_id)
            .execute()
        )

        rows = []
        for item in (resp.data or []):
            p = item.get("perguntas") or {}
            rows.append({
                "numero_pergunta": p.get("numero_pergunta"),
                "condicao": p.get("condicao"),
                "texto_pergunta": p.get("texto_pergunta"),
                "resposta_texto": item.get("resposta_texto"),
                "data_resposta": item.get("data_resposta"),
            })

        df = pd.DataFrame(rows)
        if not df.empty and "numero_pergunta" in df.columns:
            df = df.sort_values(by=["numero_pergunta"], ascending=True)
        return df

    except Exception:
        # Fallback: pega respostas simples
        resp_r = (
            supabase.table("respostas")
            .select("pergunta_id, resposta_texto, data_resposta")
            .eq("sessao_id", sessao_id)
            .execute()
        )
        r_df = pd.DataFrame(resp_r.data or [])
        if r_df.empty:
            return r_df

        # Pega perguntas envolvidas
        ids = r_df["pergunta_id"].dropna().unique().tolist()
        resp_p = (
            supabase.table("perguntas")
            .select("pergunta_id, numero_pergunta, condicao, texto_pergunta")
            .in_("pergunta_id", ids)
            .execute()
        )
        p_df = pd.DataFrame(resp_p.data or [])

        # Junta
        df = r_df.merge(p_df, on="pergunta_id", how="left")
        df = df[["numero_pergunta", "condicao", "texto_pergunta", "resposta_texto", "data_resposta"]]
        if "numero_pergunta" in df.columns:
            df = df.sort_values("numero_pergunta")
        return df


def load_evolucao(paciente_id: int | str) -> pd.DataFrame:
    """
    Tenta nested select (sessoes -> escores).
    Se falhar, faz fallback:
      - busca sessoes do paciente
      - busca escores dessas sessoes
    """
    try:
        resp = (
            supabase.table("sessoes")
            .select("sessao_id, semana, data_coleta, escores(dominio, escore)")
            .eq("paciente_id", paciente_id)
            .order("semana", desc=False)
            .execute()
        )

        rows = []
        for s in (resp.data or []):
            for e in (s.get("escores") or []):
                rows.append({
                    "semana": s.get("semana"),
                    "data_coleta": s.get("data_coleta"),
                    "dominio": e.get("dominio"),
                    "escore": e.get("escore"),
                })

        df = pd.DataFrame(rows)
        if not df.empty:
            df["data_coleta"] = pd.to_datetime(df["data_coleta"], errors="coerce")
        return df

    except Exception:
        # fallback: pega sessoes e depois escores
        s_df = load_sessoes_do_paciente(paciente_id)
        if s_df.empty:
            return pd.DataFrame()

        sessao_ids = s_df["sessao_id"].dropna().unique().tolist()
        resp_e = (
            supabase.table("escores")
            .select("sessao_id, dominio, escore")
            .in_("sessao_id", sessao_ids)
            .execute()
        )
        e_df = pd.DataFrame(resp_e.data or [])
        if e_df.empty:
            return pd.DataFrame()

        df = e_df.merge(s_df[["sessao_id", "semana", "data_coleta"]], on="sessao_id", how="left")
        df["data_coleta"] = pd.to_datetime(df["data_coleta"], errors="coerce")
        return df[["semana", "data_coleta", "dominio", "escore"]]

# ==========================================================
# SIDEBAR (menu compartilhado)
# ==========================================================
render_sidebar(
    user=st.session_state.get("user"),
    authenticated=True,
    role="patient",
    show_nav=True,
    show_logout=True,
    logout_callback=logout,
)

# ==========================================================
# MAIN
# ==========================================================
user_id = get_user_id()
if not user_id:
    st.error("Não achei o ID do usuário logado (auth.users.id) no session_state.")
    st.stop()

paciente_df = get_paciente_by_user(user_id)
if paciente_df.empty:
    st.error("Sua conta não está vinculada a um paciente (pacientes.user_id).")
    st.stop()

paciente_id = paciente_df.loc[0, "paciente_id"]
nome_paciente = paciente_df.loc[0, "nome_paciente"]
ativo = bool(paciente_df.loc[0, "ativo"])

if not ativo:
    st.warning("Seu cadastro está inativo. Fale com o administrador.")
    st.stop()

st.title("🩺 Área do Paciente")
st.caption("Selecione uma sessão e acompanhe seus registros.")

# ==========================================================
# Sidebar: seleção de sessão
# ==========================================================
sessoes_df = load_sessoes_do_paciente(paciente_id)

with st.sidebar:
    st.markdown("---")
    st.header("Sessões")

    if sessoes_df.empty:
        st.warning("Você ainda não possui sessões registradas.")
        st.stop()

    sessoes_df = sessoes_df.copy()
    sessoes_df["data_coleta"] = pd.to_datetime(sessoes_df["data_coleta"], errors="coerce")

    sessoes_df["label"] = sessoes_df.apply(
        lambda r: f"Sessão {int(r['semana'])}"
        + (f" - {r['data_coleta'].strftime('%d/%m/%Y')}" if pd.notna(r["data_coleta"]) else ""),
        axis=1,
    )

    sessao_label = st.selectbox("Selecione a sessão", sessoes_df["label"].tolist(), key="patient_sessao_label")
    sessao_id = sessoes_df.loc[sessoes_df["label"] == sessao_label, "sessao_id"].values[0]

# ==========================================================
# Header resumo
# ==========================================================
c1, c2, c3 = st.columns(3)
with c1:
    st.metric("Paciente", nome_paciente)
with c2:
    st.metric("Sessão", sessao_label)
with c3:
    origem_val = sessoes_df.loc[sessoes_df["sessao_id"] == sessao_id, "origem"].values
    st.metric("Origem", str(origem_val[0]) if len(origem_val) else "-")

st.markdown("---")

# ==========================================================
# Escores
# ==========================================================
st.subheader("📊 Indicadores da sessão")
escores_df = load_escores_da_sessao(sessao_id)

if escores_df.empty:
    st.info("Ainda não há escores para esta sessão.")
else:
    st.bar_chart(escores_df.set_index("dominio")["escore"])

st.markdown("---")

# ==========================================================
# Perguntas e Respostas
# ==========================================================
st.subheader("📝 Perguntas e respostas")
pr_df = load_perguntas_respostas(sessao_id)

if pr_df.empty:
    st.info("Ainda não há respostas registradas para esta sessão.")
else:
    cols = [c for c in ["numero_pergunta", "condicao", "texto_pergunta", "resposta_texto"] if c in pr_df.columns]
    st.dataframe(pr_df[cols], use_container_width=True, hide_index=True)

st.markdown("---")

# ==========================================================
# Evolução
# ==========================================================
st.subheader("📈 Evolução ao longo do tempo")
evo_df = load_evolucao(paciente_id)

if evo_df.empty:
    st.info("Sem dados suficientes para exibir evolução.")
else:
    pivot = evo_df.pivot_table(index="semana", columns="dominio", values="escore", aggfunc="mean").sort_index()
    st.line_chart(pivot)