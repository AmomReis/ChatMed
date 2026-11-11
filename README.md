# ChatMed

Sistema de pesquisa para coleta de respostas pelo Telegram e visualização de sessões e indicadores em painéis Streamlit, com autenticação Supabase.

[Arquitetura](docs/ARCHITECTURE.md) · [Configuração e limites](docs/SETUP.md) · [Contribuição](CONTRIBUTING.md)

## O que o projeto reúne

- Bot conversacional com coleta de respostas por domínio e sessões.
- Integração com DeepSeek usando o cliente do SDK OpenAI.
- Persistência PostgreSQL e autenticação/perfis Supabase.
- Painéis de administrador e participante em Streamlit.
- Visualizações Plotly e exportações no painel administrativo.

É um projeto de pesquisa. As avaliações automatizadas não são diagnóstico clínico nem evidência de validação clínica.

## Stack atual

Python · python-telegram-bot · Streamlit · PostgreSQL · Supabase · DeepSeek (SDK OpenAI) · pandas · Plotly · ReportLab.

O código atual não possui Dockerfile. Os scripts SQL disponíveis são referências históricas e não provisionam integralmente o ambiente atual.

## Instalação

Use Python 3.11 em ambiente virtual:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Preencha o ambiente e leia os [pré-requisitos de banco e autenticação](docs/SETUP.md) antes de executar.

Em dois terminais, a partir da raiz:

```powershell
.venv\Scripts\python -m streamlit run app.py
.venv\Scripts\python -m chat_bot.bot
```

Em Linux/macOS, substitua o executável por `.venv/bin/python`.

## Organização

| Caminho | Responsabilidade |
| --- | --- |
| app.py | Entrada web e autenticação |
| pages/admin.py | Painel administrativo, gráficos e exportações |
| pages/patient.py | Painel do participante |
| chat_bot/bot.py | Conversação, avaliação e persistência |
| chat_bot/auth_supabase.py | Autenticação e operações de usuários |
| chat_bot/supabase_session.py | Cliente vinculado à sessão |
| docs/ | Arquitetura, configuração e limitações |

## Verificação e evolução

`python -m compileall -q app.py chat_bot pages` verifica sintaxe sem iniciar bot nem acessar serviços. Não substitui testes funcionais. Não há suíte automatizada versionada.

Próximos passos: migrações completas do esquema atual e políticas de acesso, testes com respostas sintéticas e fixação das versões após validar o ambiente completo. Não use dados reais de participantes para demonstrar o projeto publicamente.
