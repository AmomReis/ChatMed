import os
import uuid
import logging
import psycopg2
import psycopg2.extras
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
from dotenv import load_dotenv
from openai import OpenAI
import asyncio


# ==========================================================
# LOG (limpo, sem spam do Telegram)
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

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")

# DeepSeek (OpenAI-compat)
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

# Postgres (Render)
DATABASE_URL = os.getenv("DATABASE_URL")
PGSSLMODE = os.getenv("PGSSLMODE", "require")

if not TELEGRAM_TOKEN:
    raise RuntimeError("Faltou TELEGRAM_TOKEN no .env")
if not DEEPSEEK_API_KEY:
    raise RuntimeError("Faltou DEEPSEEK_API_KEY no .env")
if not DATABASE_URL:
    raise RuntimeError("Faltou DATABASE_URL no .env")

# ✅ registra adaptação de UUID (mesmo assim vamos enviar como str também)
psycopg2.extras.register_uuid()

client = OpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url=DEEPSEEK_BASE_URL,
)

def get_conn():
    return psycopg2.connect(DATABASE_URL, sslmode=PGSSLMODE)

# ==========================================================
# LISTA DE PERGUNTAS (26)
# ==========================================================
LISTA_PERGUNTAS = [
    "Qual o seu nome completo?",
    "Qual o salário do cargo que gostaria de trabalhar?",
    "Quais habilidades você precisa para atuar no seu trabalho desejado? Quais cursos você precisaria fazer?",
    "Quais são os seus pontos fracos como trabalhador?",
    "Quais estratégias você usa para compensar seus pontos fracos?",
    "Quais leis de inclusão podem te ajudar?",
    "Como ocorre a contratação na área desejada?",
    "Das atividades profissionais que você já executou, quais se destacou?",
    "Quais pontos pessoais você precisa melhorar?",
    "Em que tipos de trabalho você poderia se adaptar?",
    "Qual a formação necessária para atuar na área?",
    "Quais requisitos de experiência são necessários?",
    "Quais estratégias você pode usar para compensar dificuldades?",
    "Quais leis de inclusão podem te ajudar nessas vagas?",
    "Como costuma ocorrer a contratação na área?",
    "Liste habilidades necessárias para ser um bom profissional.",
    "Qual a formação mínima necessária?",
    "Descreva suas dificuldades como trabalhador.",
    "Escreva estratégias para cada dificuldade.",
    "Pesquise uma lei de inclusão que pode te ajudar.",
    "Como pessoas da área costumam conseguir trabalho?",
    "Quais empresas oferecem vagas nessa área?",
    "Você conhece alguém que pode indicar vaga?",
    "Liste conhecimentos necessários para atuar.",
    "Qual formação necessária nessa área?",
    "Pesquise uma lei estadual de inclusão."
]

# ==========================================================
# AVALIAÇÃO DE COMPORTAMENTO
# ==========================================================
def avaliar_comportamento(resposta: str, dominio: str) -> float:
    definicoes = {
        "Curiosidade": (
            "Curiosidade = explorar o mercado de trabalho. "
            "Indicadores: pesquisar, buscar informações, citar fontes/empresas/áreas, perguntas investigativas, exploração ativa."
        ),
        "Controle": (
            "Controle = tomar decisões informadas. "
            "Indicadores: comparar opções, justificar escolhas, critérios, prós/contras, passos de decisão, decisão baseada em informação."
        ),
        "Preocupação": (
            "Preocupação = planejar a rotina relacionada ao trabalho/carreira. "
            "Indicadores: planejamento, etapas, prazos, rotina/agenda, metas, organização do tempo, antecipação de obstáculos."
        )
    }

    prompt = f"""
Você é um avaliador independente. Pontue a resposta segundo critérios operacionais (qualidade e evidência do comportamento-alvo).

Domínio: {dominio}
Definição: {definicoes.get(dominio, "")}

Rúbrica:
- 0.0 = não responde, "não sei", fora do tema, ou não evidencia o comportamento-alvo.
- 0.5 = evidencia parcial, mas vaga/genérica, sem detalhes, sem exemplo, sem plano ou critério claro.
- 1.0 = evidencia clara e específica, com detalhes concretos (ex.: exemplos, passos, critérios, fontes, prazos/planejamento).

Regras:
- Responda APENAS com um número decimal entre 0 e 1 (ex.: 0.0, 0.5, 0.8, 1.0). Sem texto.

Resposta:
{resposta}
"""
    r = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    try:
        return float(r.choices[0].message.content.strip())
    except Exception:
        return 0.0

# ==========================================================
# BANCO — PACIENTE, SESSÃO E RESPOSTA (POSTGRES)
# ==========================================================
def get_or_create_paciente(chat_id: int) -> str:
    """
    Retorna paciente_id como string (UUID)
    """
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT paciente_id FROM pacientes WHERE telegram_chat_id = %s",
            (chat_id,),
        )
        row = cur.fetchone()

        if row:
            pid = str(row[0])
        else:
            pid = str(uuid.uuid4())
            cur.execute(
                """
                INSERT INTO pacientes (paciente_id, telegram_chat_id, consentimento, data_consentimento)
                VALUES (%s, %s, TRUE, NOW())
                """,
                (pid, chat_id),
            )

        conn.commit()
        return pid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def criar_sessao(paciente_id: str) -> str:
    """
    Retorna sessao_id como string (UUID)
    """
    conn = get_conn()
    try:
        cur = conn.cursor()

        cur.execute(
            "SELECT COALESCE(MAX(semana), 0) + 1 FROM sessoes WHERE paciente_id = %s",
            (paciente_id,),
        )
        nova_semana = cur.fetchone()[0]

        sessao_id = str(uuid.uuid4())

        cur.execute(
            """
            INSERT INTO sessoes (sessao_id, paciente_id, semana, origem, data_coleta)
            VALUES (%s, %s, %s, 'telegram', NOW())
            """,
            (sessao_id, paciente_id, nova_semana),
        )

        conn.commit()
        return sessao_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def salvar_resposta(sessao_id: str, numero_pergunta: int, texto_resposta: str) -> str:
    conn = get_conn()
    try:
        cur = conn.cursor()

        cur.execute(
            "SELECT pergunta_id, condicao FROM perguntas WHERE numero_pergunta = %s",
            (numero_pergunta,),
        )
        row = cur.fetchone()
        if not row:
            raise RuntimeError(f"Pergunta numero_pergunta={numero_pergunta} não encontrada na tabela perguntas.")

        pergunta_id, condicao = str(row[0]), row[1]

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
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def atualizar_nome_paciente(paciente_id: str, nome: str) -> None:
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE pacientes SET nome_paciente = %s WHERE paciente_id = %s",
            (nome, paciente_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def salvar_escores(sessao_id: str, respostas_por_dominio: dict) -> None:
    conn = get_conn()
    try:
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
                (escore_id, sessao_id, dominio, float(media), DEEPSEEK_MODEL, "rubrica_prof_diego_v1"),
            )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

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
# SESSÃO TEMPORÁRIA EM MEMÓRIA
# ==========================================================
sessions = {}

def iniciar_sessao(chat_id):
    sessions[chat_id] = {
        "idx": 0,
        "sessao_id": None,
        "paciente_id": None,
        "consent": False,
        "dominios": {"Curiosidade": [], "Controle": [], "Preocupação": []}
    }

# ==========================================================
# HANDLERS DO BOT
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

    if not sess["consent"]:
        if msg.upper() == "SIM":
            sess["consent"] = True

            paciente_id = get_or_create_paciente(chat_id)
            sess["paciente_id"] = paciente_id
            sess["sessao_id"] = criar_sessao(paciente_id)

            await update.message.reply_text("Obrigado! Vamos começar 😊")
            await update.message.reply_text(LISTA_PERGUNTAS[0])
            return

        elif msg.upper() == "NAO":
            await update.message.reply_text("Ok, suas respostas não serão armazenadas. Sessão encerrada.")
            del sessions[chat_id]
            return

        await update.message.reply_text("Responda SIM ou NAO.")
        return

    numero = sess["idx"] + 1
    condicao = salvar_resposta(sess["sessao_id"], numero, msg)

    if numero == 1:
        atualizar_nome_paciente(sess["paciente_id"], msg)

    dominio = condicao
    if dominio in sess["dominios"]:
        nota = avaliar_comportamento(msg, dominio)
        sess["dominios"][dominio].append(nota)

    sess["idx"] += 1

    if sess["idx"] < len(LISTA_PERGUNTAS):
        await update.message.reply_text(LISTA_PERGUNTAS[sess["idx"]])
        return

    salvar_escores(sess["sessao_id"], sess["dominios"])
    await update.message.reply_text("Obrigado! Suas respostas foram registradas com sucesso ✔")
    del sessions[chat_id]

# ✅ handler de erro pra parar o aviso e logar direito
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.exception("Erro no bot:", exc_info=context.error)

# ==========================================================
# MAIN
# ==========================================================
def main():
    logger.info("🤖 Bot iniciado com sucesso!")

    # ✅ Cria e define um event loop (necessário no Python 3.14+)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.add_error_handler(error_handler)

    app.run_polling()

if __name__ == "__main__":
    main()