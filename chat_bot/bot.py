import os
import uuid
import logging
import asyncio
import re
import unicodedata
from typing import Any

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv
from openai import OpenAI
from supabase import create_client
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from chat_bot.auth_supabase import SUPABASE_SERVICE_ROLE_KEY, SUPABASE_URL

# ==========================================================
# LOG
# ==========================================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s")
logger = logging.getLogger(__name__)

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
logging.getLogger("telegram.ext").setLevel(logging.WARNING)

# ==========================================================
# ENV
# ==========================================================
load_dotenv()

def normalize_env(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip().strip('"').strip("'")

def env_bool(name: str, default: bool = False) -> bool:
    value = normalize_env(os.getenv(name))
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "sim", "on"}

TELEGRAM_TOKEN = normalize_env(os.getenv("TELEGRAM_TOKEN"))
DEEPSEEK_API_KEY = normalize_env(os.getenv("DEEPSEEK_API_KEY"))
DEEPSEEK_BASE_URL = normalize_env(os.getenv("DEEPSEEK_BASE_URL")) or "https://api.deepseek.com"
DEEPSEEK_MODEL = normalize_env(os.getenv("DEEPSEEK_MODEL")) or "deepseek-chat"
DATABASE_URL = normalize_env(os.getenv("DATABASE_URL"))
PGSSLMODE = normalize_env(os.getenv("PGSSLMODE")) or "require"
TEST_MODE_DEFAULT = env_bool("TEST_MODE", default=False)

if not TELEGRAM_TOKEN:
    raise RuntimeError("Faltou TELEGRAM_TOKEN no .env")
if not DEEPSEEK_API_KEY:
    raise RuntimeError("Faltou DEEPSEEK_API_KEY no .env")
if not DATABASE_URL:
    raise RuntimeError("Faltou DATABASE_URL no .env")
if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
    raise RuntimeError("Faltou SUPABASE_URL ou SUPABASE_SERVICE_ROLE_KEY no .env")

psycopg2.extras.register_uuid()

client = OpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url=DEEPSEEK_BASE_URL,
)

# ==========================================================
# DOMÍNIOS / PERGUNTAS FIXAS
# ==========================================================
DOMINIOS_ORDEM = [
    "Autoconsciência",
    "Decisão",
    "Planejamento",
    "Resolução de problemas",
]

DOMINIO_CONTROLE = "Resolução de problemas"

PERGUNTA_DECISAO = (
    "A partir do que estamos discutindo no grupo, qual pequena decisão você tomou "
    "hoje sobre seu futuro profissional? Explique aqui como fez para decidir."
)

PERGUNTA_PLANEJAMENTO = (
    "Escreva as etapas de alguma atividade relacionada a trabalho que você irá "
    "realizar hoje, amanhã ou em alguns dias."
)

PERGUNTA_RESOLUCAO = (
    "Descreva um problema que você precisou resolver hoje. Como você fez para resolver?"
)

# ==========================================================
# CRONOGRAMA DO DOCUMENTO
# Cada item representa UMA coleta/envio.
# Quando autoconsciencia = None, é dia sem questionário.
# ==========================================================
CRONOGRAMA_COLETAS = [
    {"sessao": 1, "data": "07/04", "fase": "Linha de base", "autoconsciencia": "Qual o salário do cargo que gostaria de trabalhar?"},
    {"sessao": 1, "data": "09/04", "fase": "Linha de base", "autoconsciencia": "Quais habilidades você precisa para atuar no seu trabalho desejado? Quais cursos você precisaria fazer?"},
    {"sessao": 2, "data": "14/04", "fase": "Linha de base", "autoconsciencia": "Quais os seus pontos fortes como trabalhador? O que você sabe fazer bem?"},
    {"sessao": 2, "data": "16/04", "fase": "Linha de base", "autoconsciencia": "Quais os seus pontos fracos como trabalhador? O que você tem mais dificuldade relacionado ao seu trabalho desejado?"},
    {"sessao": 3, "data": "22/04", "fase": "Linha de base", "autoconsciencia": "Quais estratégias você tem usado para compensar cada um dos seus pontos fracos no trabalho?"},
    {"sessao": 3, "data": "23/04", "fase": "Linha de base", "autoconsciencia": "Quais as leis de inclusão podem te ajudar a conseguir as vagas que você deseja?"},
    {"sessao": 4, "data": "28/04", "fase": "Autoconsciência", "autoconsciencia": "Das atividades profissionais que você já executou, quais as que você mais se destacou? Descreva como eram essas atividades."},
    {"sessao": 4, "data": "30/04", "fase": "Autoconsciência", "autoconsciencia": "Quais os pontos pessoais que você precisa melhorar no trabalho?"},
    {"sessao": 5, "data": "05/05", "fase": "Autoconsciência", "autoconsciencia": "Em que tipos de trabalhos você acredita que poderia se adaptar e ter suas necessidades atendidas?"},
    {"sessao": 5, "data": "07/05", "fase": "Autoconsciência", "autoconsciencia": "Quais os requisitos de experiência para você atuar na sua área de interesse? Quais cursos ou habilidades é preciso ter para poder atuar nessa área?"},
    {"sessao": 6, "data": "12/05", "fase": "Autoconsciência", "autoconsciencia": None},
    {"sessao": 6, "data": "14/05", "fase": "Autoconsciência", "autoconsciencia": None},
    {"sessao": 7, "data": "19/05", "fase": "Autoconsciência", "autoconsciencia": None},
    {"sessao": 7, "data": "21/05", "fase": "Autoconsciência", "autoconsciencia": None},
    {"sessao": 8, "data": "26/05", "fase": "Autoconsciência", "autoconsciencia": None},
    {"sessao": 8, "data": "28/05", "fase": "Autoconsciência", "autoconsciencia": None},
    {"sessao": 9, "data": "02/06", "fase": "Autoconsciência", "autoconsciencia": "Quais os seus pontos fracos como trabalhador?"},
    {"sessao": 9, "data": "04/06", "fase": "Autoconsciência", "autoconsciencia": "Quais estratégias posso utilizar para compensar cada um dos meus pontos fracos no trabalho?"},
    {"sessao": 10, "data": "09/06", "fase": "Autoconsciência", "autoconsciencia": "Quais as leis de inclusão podem te ajudar a conseguir essas vagas?"},
    {"sessao": 10, "data": "11/06", "fase": "Autoconsciência", "autoconsciencia": "Como que costuma ocorrer a contratação na área você quer trabalhar?"},
    {"sessao": 11, "data": "16/06", "fase": "Decisão", "autoconsciencia": "Qual a formação mínima para atuar nessa área que você gostaria?"},
    {"sessao": 11, "data": "18/06", "fase": "Decisão", "autoconsciencia": "Qual a formação mínima para atuar nessa área que você gostaria?"},
    {"sessao": 12, "data": "23/06", "fase": "Decisão", "autoconsciencia": "Qual a formação mínima para atuar nessa área que você gostaria?"},
    {"sessao": 12, "data": "25/06", "fase": "Decisão", "autoconsciencia": "Reveja suas anotações do grupo e escreva abaixo suas dificuldades como trabalhador. Escreva em detalhes o que você pode ter dificuldade para fazer."},
    {"sessao": 13, "data": "30/06", "fase": "Decisão", "autoconsciencia": "Reveja suas anotações do grupo e escreva abaixo suas dificuldades como trabalhador. Escreva em detalhes o que você pode ter dificuldade para fazer."},
    {"sessao": 13, "data": "01/07", "fase": "Decisão", "autoconsciencia": "Releia as dificuldades que você escreveu no formulário anterior e escreva as estratégias que pode utilizar para cada uma delas."},
    {"sessao": 14, "data": "07/07", "fase": "Planejamento", "autoconsciencia": "Faça uma pesquisa na internet sobre alguma lei de inclusão que podem te ajudar a conseguir vagas de trabalho. Escreva aqui a lei que encontrou."},
    {"sessao": 14, "data": "09/07", "fase": "Planejamento", "autoconsciencia": "Faça uma pesquisa na internet e escreva quais empresas que costumam oferecer vagas nessa área em Curitiba."},
    {"sessao": 15, "data": "14/07", "fase": "Planejamento", "autoconsciencia": "Você conhece alguém que já trabalha na área que poderia te ajudar ou te indicar alguma vaga disponível?"},
    {"sessao": 15, "data": "16/07", "fase": "Planejamento", "autoconsciencia": "Faça uma pesquisa e liste aqui quais os conhecimentos necessários para ser um bom profissional na sua área de interesse."},
    {"sessao": 16, "data": "21/07", "fase": "Planejamento", "autoconsciencia": "Quais as suas dificuldades no trabalho?"},
    {"sessao": 16, "data": "23/07", "fase": "Planejamento", "autoconsciencia": "Quais estratégias você tem utilizado para lidar com suas dificuldades no trabalho?"},
]

# ==========================================================
# CONEXÕES
# ==========================================================
def get_conn():
    try:
        conn = psycopg2.connect(DATABASE_URL, sslmode=PGSSLMODE)
        if conn is None:
            raise RuntimeError("psycopg2.connect retornou None.")
        return conn
    except Exception as e:
        logger.exception("Falha ao abrir conexão com o PostgreSQL")
        raise RuntimeError(f"Erro ao conectar no PostgreSQL: {e}") from e

def get_supabase_admin():
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

# ==========================================================
# HELPERS
# ==========================================================
def safe_rollback(conn):
    if conn is not None:
        try:
            conn.rollback()
        except Exception:
            logger.exception("Falha no rollback")

def safe_close(conn):
    if conn is not None:
        try:
            conn.close()
        except Exception:
            logger.exception("Falha ao fechar conexão")

def normalizar_texto(texto: str) -> str:
    texto = (texto or "").strip().lower()
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    texto = re.sub(r"\s+", " ", texto)
    texto = re.sub(r"[“”\"'`´]", "", texto)
    texto = re.sub(r"\s*([?.!,;:])", r"\1", texto)
    return texto.strip()

# ==========================================================
# IA
# ==========================================================
def avaliar_comportamento(resposta: str, dominio: str) -> float:
    rubricas = {
        "Autoconsciência": """
Você irá avaliar a resposta no domínio Autoconsciência.

Critérios:
- 1.0 = respondeu a pergunta de maneira apropriada E demonstrou que pesquisou, sem responder apenas com o que imagina.
- 0.5 = pesquisou, mas não respondeu adequadamente à pergunta.
- 0.5 = respondeu adequadamente, mas sem demonstrar pesquisa.
- 0.0 = não atende aos critérios acima.

Responda APENAS com um destes valores:
0.0, 0.5, 1.0
""",
        "Decisão": """
Você irá avaliar a resposta no domínio Decisão.

Critérios:
- 1.0 = apresentou: vantagens de uma escolha + desvantagens da mesma escolha + uma pequena decisão tomada + mostrou que refletiu com base em dados da realidade.
- 0.75 = apresentou vantagens + desvantagens + pequena decisão, mas sem base em dados pesquisados, apenas no que imagina.
- 0.5 = apresentou dois dos itens acima.
- 0.25 = apresentou apenas um dos itens acima.
- 0.0 = não apresentou nenhum dos itens acima.

Responda APENAS com um destes valores:
0.0, 0.25, 0.5, 0.75, 1.0
""",
        "Planejamento": """
Você irá avaliar a resposta no domínio Planejamento.

Critérios:
- 1.0 = escreveu o objetivo geral da tarefa + um passo a passo com pelo menos 3 passos relacionados ao trabalho ou carreira.
- 0.75 = escreveu um passo a passo com pelo menos 3 passos relacionados ao trabalho ou carreira, mas sem o objetivo geral.
- 0.5 = escreveu um passo a passo com 2 passos relacionados ao trabalho/carreira OU escreveu 3 ou mais passos sem relação com trabalho/carreira.
- 0.25 = escreveu um passo a passo com 2 passos sem relação com trabalho/carreira.
- 0.0 = escreveu apenas um passo OU outra resposta sem relação com a pergunta.

Responda APENAS com um destes valores:
0.0, 0.25, 0.5, 0.75, 1.0
""",
        "Resolução de problemas": """
Você irá avaliar a resposta no domínio Resolução de problemas.

Critérios:
- 1.0 = usou os 4 elementos: PROBLEMA + OBJETIVO + PROCESSO + RESULTADO.
- 0.75 = usou 3 dos 4 elementos.
- 0.5 = usou 2 dos 4 elementos.
- 0.25 = usou 1 dos 4 elementos.
- 0.0 = não respondeu corretamente ou não usou nenhum elemento.

Responda APENAS com um destes valores:
0.0, 0.25, 0.5, 0.75, 1.0
""",
    }

    prompt = f"""
Você é um avaliador objetivo de questionário clínico/profissional.

Domínio avaliado: {dominio}

{rubricas.get(dominio, '')}

Resposta do participante:
{resposta}
"""

    try:
        r = client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        valor = r.choices[0].message.content.strip().replace(",", ".")
        nota = float(valor)
        if nota in {0.0, 0.25, 0.5, 0.75, 1.0}:
            return nota
        return 0.0
    except Exception:
        logger.exception("Falha ao avaliar comportamento com IA")
        return 0.0

# ==========================================================
# BANCO
# ==========================================================
def get_or_create_paciente(chat_id: int) -> str:
    sb = get_supabase_admin()

    resp = (
        sb.table("pacientes")
        .select("paciente_id")
        .eq("telegram_chat_id", chat_id)
        .limit(1)
        .execute()
    )

    data = resp.data or []
    if data:
        return data[0]["paciente_id"]

    novo_id = str(uuid.uuid4())

    sb.table("pacientes").insert(
        {
            "paciente_id": novo_id,
            "telegram_chat_id": chat_id,
            "consentimento": True,
        }
    ).execute()

    return novo_id

def contar_coletas_do_paciente(paciente_id: str, origem: str = "telegram") -> int:
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*)
            FROM sessoes
            WHERE paciente_id = %s
              AND origem = %s
            """,
            (paciente_id, origem),
        )
        return int(cur.fetchone()[0])
    finally:
        safe_close(conn)

def obter_cronograma_da_proxima_coleta(paciente_id: str, modo_teste: bool = False, indice_teste: int | None = None) -> dict[str, Any] | None:
    if modo_teste:
        if indice_teste is None:
            indice_teste = 0
        if 0 <= indice_teste < len(CRONOGRAMA_COLETAS):
            return CRONOGRAMA_COLETAS[indice_teste]
        return None

    total_coletas = contar_coletas_do_paciente(paciente_id, origem="telegram")
    proximo_indice = total_coletas

    if proximo_indice >= len(CRONOGRAMA_COLETAS):
        return None

    return CRONOGRAMA_COLETAS[proximo_indice]

def criar_sessao(paciente_id: str, cronograma: dict[str, Any], origem: str = "telegram") -> str:
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor()
        sessao_id = str(uuid.uuid4())

        cur.execute(
            """
            INSERT INTO sessoes (sessao_id, paciente_id, semana, origem, data_coleta)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (sessao_id, paciente_id, int(cronograma["sessao"]), origem),
        )

        conn.commit()
        return sessao_id

    except Exception as e:
        safe_rollback(conn)
        raise RuntimeError(f"Erro ao criar sessão: {e}") from e

    finally:
        safe_close(conn)

def buscar_pergunta_por_texto(texto: str, condicao: str) -> dict[str, Any]:
    """
    Busca robusta:
    1) tenta match exato
    2) se falhar, busca por condicao e compara versão normalizada em Python
    """
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute(
            """
            SELECT pergunta_id, numero_pergunta, texto_pergunta, condicao
            FROM perguntas
            WHERE texto_pergunta = %s
              AND condicao = %s
            LIMIT 1
            """,
            (texto, condicao),
        )
        row = cur.fetchone()

        if row:
            return {
                "pergunta_id": str(row[0]),
                "numero_pergunta": int(row[1]),
                "texto_pergunta": row[2],
                "condicao": row[3],
            }

        cur.execute(
            """
            SELECT pergunta_id, numero_pergunta, texto_pergunta, condicao
            FROM perguntas
            WHERE condicao = %s
            ORDER BY numero_pergunta
            """,
            (condicao,),
        )
        rows = cur.fetchall()

        alvo = normalizar_texto(texto)
        for item in rows:
            texto_banco = item[2]
            if normalizar_texto(texto_banco) == alvo:
                return {
                    "pergunta_id": str(item[0]),
                    "numero_pergunta": int(item[1]),
                    "texto_pergunta": item[2],
                    "condicao": item[3],
                }

        candidatos = [r[2] for r in rows[:5]]
        raise RuntimeError(
            f"Pergunta não encontrada para condicao='{condicao}'. "
            f"Texto procurado='{texto}'. Exemplos no banco={candidatos}"
        )

    finally:
        safe_close(conn)

def buscar_perguntas_da_coleta(cronograma: dict[str, Any]) -> list[dict[str, Any]]:
    autoconsciencia_txt = cronograma["autoconsciencia"]
    if not autoconsciencia_txt:
        return []

    return [
        buscar_pergunta_por_texto(autoconsciencia_txt, "Autoconsciência"),
        buscar_pergunta_por_texto(PERGUNTA_DECISAO, "Decisão"),
        buscar_pergunta_por_texto(PERGUNTA_PLANEJAMENTO, "Planejamento"),
        buscar_pergunta_por_texto(PERGUNTA_RESOLUCAO, "Resolução de problemas"),
    ]

def salvar_resposta(sessao_id: str, pergunta_id: str, texto_resposta: str) -> str:
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute(
            "SELECT condicao FROM perguntas WHERE pergunta_id = %s",
            (pergunta_id,),
        )
        row = cur.fetchone()

        if not row:
            raise RuntimeError(f"Pergunta com pergunta_id={pergunta_id} não encontrada.")

        condicao = row[0]
        resposta_id = str(uuid.uuid4())

        cur.execute(
            """
            INSERT INTO respostas (resposta_id, sessao_id, pergunta_id, resposta_texto)
            VALUES (%s, %s, %s, %s)
            """,
            (resposta_id, sessao_id, pergunta_id, texto_resposta),
        )

        conn.commit()
        return condicao

    except Exception as e:
        safe_rollback(conn)
        raise RuntimeError(f"Erro ao salvar resposta: {e}") from e

    finally:
        safe_close(conn)

def atualizar_nome_paciente(paciente_id: str, nome: str) -> None:
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "UPDATE pacientes SET nome_paciente = %s WHERE paciente_id = %s",
            (nome, paciente_id),
        )
        conn.commit()
    except Exception as e:
        safe_rollback(conn)
        raise RuntimeError(f"Erro ao atualizar nome do paciente: {e}") from e
    finally:
        safe_close(conn)

def salvar_escores(sessao_id: str, respostas_por_dominio: dict[str, list[float]]) -> None:
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor()

        for dominio, lista_notas in respostas_por_dominio.items():
            if not lista_notas:
                continue

            media = sum(lista_notas) / len(lista_notas)
            escore_id = str(uuid.uuid4())

            cur.execute(
                """
                INSERT INTO escores (escore_id, sessao_id, dominio, escore, modelo, prompt_versao)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    escore_id,
                    sessao_id,
                    dominio,
                    float(media),
                    DEEPSEEK_MODEL,
                    "rubrica_doc_reuniao_1_v1",
                ),
            )

        conn.commit()
    except Exception as e:
        safe_rollback(conn)
        raise RuntimeError(f"Erro ao salvar escores: {e}") from e
    finally:
        safe_close(conn)

# ==========================================================
# CONSENTIMENTO
# ==========================================================
CONSENT = """
📘 *Termo de Consentimento*

Este chatbot coleta informações para fins de acompanhamento clínico.
Você autoriza o armazenamento das suas respostas?

*Responda:* SIM ou NAO
"""

# ==========================================================
# SESSÃO TEMPORÁRIA
# ==========================================================
sessions: dict[int, dict[str, Any]] = {}

def iniciar_sessao(chat_id: int):
    sessions[chat_id] = {
        "idx": 0,
        "sessao_id": None,
        "paciente_id": None,
        "consent": False,
        "perguntas": [],
        "cronograma": None,
        "modo_teste": TEST_MODE_DEFAULT,
        "indice_coleta_teste": 0,
        "ultima_coleta_teste": None,
        "dominios": {
            "Autoconsciência": [],
            "Decisão": [],
            "Planejamento": [],
            "Resolução de problemas": [],
        },
    }

def resumo_status(sess: dict[str, Any]) -> str:
    cronograma = sess.get("cronograma")
    coleta_txt = "nenhuma"
    if cronograma:
        coleta_txt = f"sessão {cronograma['sessao']} - {cronograma['data']} - {cronograma['fase']}"

    return (
        f"Modo teste: {'ON' if sess.get('modo_teste') else 'OFF'}\n"
        f"Índice atual: {sess.get('idx', 0)}\n"
        f"Coleta carregada: {coleta_txt}\n"
        f"Perguntas carregadas: {len(sess.get('perguntas', []))}"
    )

def limpar_sessao_fluxo(sess: dict[str, Any]) -> None:
    sess["idx"] = 0
    sess["sessao_id"] = None
    sess["perguntas"] = []
    sess["cronograma"] = None
    sess["dominios"] = {
        "Autoconsciência": [],
        "Decisão": [],
        "Planejamento": [],
        "Resolução de problemas": [],
    }

async def preparar_coleta(update: Update, chat_id: int) -> bool:
    sess = sessions[chat_id]
    paciente_id = sess["paciente_id"]

    cronograma = obter_cronograma_da_proxima_coleta(
        paciente_id=paciente_id,
        modo_teste=sess["modo_teste"],
        indice_teste=sess.get("indice_coleta_teste"),
    )

    if cronograma is None:
        await update.message.reply_text(
            "Nenhuma coleta disponível para esse modo/configuração."
        )
        return False

    sess["cronograma"] = cronograma

    if not cronograma["autoconsciencia"]:
        await update.message.reply_text(
            f"Esta coleta está marcada como sem questionário "
            f"(sessão {cronograma['sessao']} - {cronograma['data']})."
        )
        return False

    origem = "telegram_teste" if sess["modo_teste"] else "telegram"
    sess["sessao_id"] = criar_sessao(paciente_id, cronograma, origem=origem)
    sess["perguntas"] = buscar_perguntas_da_coleta(cronograma)
    sess["idx"] = 0
    sess["dominios"] = {
        "Autoconsciência": [],
        "Decisão": [],
        "Planejamento": [],
        "Resolução de problemas": [],
    }

    if sess["modo_teste"]:
        sess["ultima_coleta_teste"] = sess.get("indice_coleta_teste")

    await update.message.reply_text(
        f"Obrigado! Vamos começar 😊\n"
        f"Sessão {cronograma['sessao']} - coleta de {cronograma['data']}\n"
        f"Fase: {cronograma['fase']}\n"
        f"Modo: {'TESTE' if sess['modo_teste'] else 'PRODUÇÃO'}"
    )
    await update.message.reply_text(sess["perguntas"][0]["texto_pergunta"])
    return True

# ==========================================================
# COMANDOS DE TESTE
# ==========================================================
async def cmd_reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id not in sessions:
        iniciar_sessao(chat_id)
    else:
        modo_teste = sessions[chat_id].get("modo_teste", TEST_MODE_DEFAULT)
        indice = sessions[chat_id].get("indice_coleta_teste", 0)
        iniciar_sessao(chat_id)
        sessions[chat_id]["modo_teste"] = modo_teste
        sessions[chat_id]["indice_coleta_teste"] = indice

    await update.message.reply_text("Sessão reiniciada com sucesso.")

async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id not in sessions:
        iniciar_sessao(chat_id)
    await update.message.reply_text(resumo_status(sessions[chat_id]))

async def cmd_teste_on(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id not in sessions:
        iniciar_sessao(chat_id)

    sessions[chat_id]["modo_teste"] = True
    await update.message.reply_text(
        "Modo teste ativado.\n"
        "Agora você pode usar /coleta N para abrir qualquer coleta do cronograma."
    )

async def cmd_teste_off(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id not in sessions:
        iniciar_sessao(chat_id)

    sessions[chat_id]["modo_teste"] = False
    await update.message.reply_text("Modo teste desativado. O bot voltou ao modo produção.")

async def cmd_coleta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id not in sessions:
        iniciar_sessao(chat_id)

    sess = sessions[chat_id]
    sess["modo_teste"] = True

    if not context.args:
        await update.message.reply_text("Use assim: /coleta 1")
        return

    try:
        indice = int(context.args[0]) - 1
    except Exception:
        await update.message.reply_text("Use assim: /coleta 1")
        return

    if indice < 0 or indice >= len(CRONOGRAMA_COLETAS):
        await update.message.reply_text(
            f"Coleta inválida. Informe um número entre 1 e {len(CRONOGRAMA_COLETAS)}."
        )
        return

    sess["indice_coleta_teste"] = indice
    coleta = CRONOGRAMA_COLETAS[indice]

    await update.message.reply_text(
        f"Coleta de teste selecionada:\n"
        f"- índice: {indice + 1}\n"
        f"- sessão: {coleta['sessao']}\n"
        f"- data: {coleta['data']}\n"
        f"- fase: {coleta['fase']}"
    )

async def cmd_repetir(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id not in sessions:
        iniciar_sessao(chat_id)

    sess = sessions[chat_id]
    sess["modo_teste"] = True

    ultima = sess.get("ultima_coleta_teste")
    if ultima is None:
        await update.message.reply_text(
            "Ainda não há coleta de teste anterior para repetir. Use /coleta N primeiro."
        )
        return

    sess["indice_coleta_teste"] = ultima
    await update.message.reply_text(f"Última coleta de teste selecionada novamente: {ultima + 1}")

# ==========================================================
# HANDLERS
# ==========================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    iniciar_sessao(chat_id)
    await update.message.reply_markdown(CONSENT)

async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    msg = update.message.text.strip()

    if chat_id not in sessions:
        iniciar_sessao(chat_id)

    sess = sessions[chat_id]

    try:
        # --------------------------------------------------
        # CONSENTIMENTO
        # --------------------------------------------------
        if not sess["consent"]:
            if msg.upper() == "SIM":
                sess["consent"] = True

                paciente_id = get_or_create_paciente(chat_id)
                sess["paciente_id"] = paciente_id

                ok = await preparar_coleta(update, chat_id)
                if not ok:
                    del sessions[chat_id]
                    return
                return

            if msg.upper() == "NAO":
                await update.message.reply_text(
                    "Ok, suas respostas não serão armazenadas. Sessão encerrada."
                )
                del sessions[chat_id]
                return

            await update.message.reply_text("Responda SIM ou NAO.")
            return

        # --------------------------------------------------
        # FLUXO PRINCIPAL
        # --------------------------------------------------
        if not sess["perguntas"]:
            await update.message.reply_text(
                "Não há perguntas carregadas para esta sessão. "
                "Use /reset e depois /start, ou em teste use /coleta N."
            )
            return

        pergunta_atual = sess["perguntas"][sess["idx"]]
        condicao = salvar_resposta(
            sess["sessao_id"],
            pergunta_atual["pergunta_id"],
            msg,
        )

        if sess["idx"] == 0 and "nome" in pergunta_atual["texto_pergunta"].lower():
            atualizar_nome_paciente(sess["paciente_id"], msg)

        if condicao in sess["dominios"]:
            nota = avaliar_comportamento(msg, condicao)
            sess["dominios"][condicao].append(nota)

        sess["idx"] += 1

        if sess["idx"] < len(sess["perguntas"]):
            await update.message.reply_text(sess["perguntas"][sess["idx"]]["texto_pergunta"])
            return

        salvar_escores(sess["sessao_id"], sess["dominios"])

        medias = []
        for dominio, notas in sess["dominios"].items():
            media = (sum(notas) / len(notas)) if notas else 0.0
            tag = " (controle)" if dominio == DOMINIO_CONTROLE else ""
            medias.append(f"- {dominio}{tag}: {media:.2f}")

        await update.message.reply_text(
            "Obrigado! Suas respostas foram registradas com sucesso ✔\n\n"
            "Pontuações desta coleta:\n"
            + "\n".join(medias)
        )

        if sess["modo_teste"]:
            limpar_sessao_fluxo(sess)
        else:
            del sessions[chat_id]

    except Exception as e:
        logger.exception("Erro no fluxo principal do bot")
        await update.message.reply_text(
            f"Ocorreu um erro ao processar sua sessão: {e}"
        )
        if chat_id in sessions:
            del sessions[chat_id]

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.exception("Erro no bot:", exc_info=context.error)

def main():
    logger.info("🤖 Bot iniciado com sucesso!")

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", cmd_reset))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("teste_on", cmd_teste_on))
    app.add_handler(CommandHandler("teste_off", cmd_teste_off))
    app.add_handler(CommandHandler("coleta", cmd_coleta))
    app.add_handler(CommandHandler("repetir", cmd_repetir))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.add_error_handler(error_handler)

    app.run_polling()

if __name__ == "__main__":
    main()