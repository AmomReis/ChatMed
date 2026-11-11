# Configuração

## Ambiente

Copie .env.example para .env e use credenciais próprias de desenvolvimento.

| Variável | Componente |
| --- | --- |
| TELEGRAM_TOKEN | Bot Telegram |
| DEEPSEEK_API_KEY | Cliente de IA |
| DEEPSEEK_BASE_URL / DEEPSEEK_MODEL | Endpoint e modelo; padrões no exemplo |
| DATABASE_URL | PostgreSQL, utilizado por bot e painel administrativo |
| PGSSLMODE | SSL PostgreSQL; padrão require |
| SUPABASE_URL / SUPABASE_ANON_KEY | Autenticação e acesso por sessão |
| SUPABASE_SERVICE_ROLE_KEY | Operações privilegiadas do servidor |

## Banco e autenticação: pré-requisito ainda não automatizado

O código exige tabelas de pacientes, sessões, perguntas, respostas e escores, além de profiles, usuários no Supabase Auth e vínculos usados pelo painel do participante. As políticas RLS devem permitir somente o acesso correspondente a cada usuário.

**Não execute os SQL antigos em um banco com dados:** Schema Postgres.sql contém DROP TABLE com CASCADE. Tabelas Banco de Dados.sql corresponde ao histórico SQL Server. Nenhum deles deve ser apresentado como migração completa e segura da versão atual.

Antes de um teste funcional, compare as colunas consultadas pelos módulos Python com o esquema do ambiente de desenvolvimento e providencie as migrações e políticas faltantes. A documentação não afirma que um clone isolado funciona sem essa preparação.

## Checklist de demonstração

1. Ambiente isolado e contas fictícias, com profiles e vínculos configurados.
2. Login e logout para administrador e participante.
3. Tentativa de acesso a dados de outro participante bloqueada no banco.
4. Coleta no Telegram, gravação da resposta e leitura no painel.
5. Falha do provedor de IA e indisponibilidade do banco.
6. Exportações somente de dados sintéticos.

A verificação de sintaxe não executa esta lista. A validação ponta a ponta requer credenciais e ambiente configurado.
