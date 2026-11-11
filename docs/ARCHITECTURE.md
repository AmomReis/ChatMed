# Arquitetura

```mermaid
flowchart LR
  Participante --> Telegram
  Telegram --> Bot[chat_bot.bot]
  Bot --> LLM[DeepSeek via SDK OpenAI]
  Bot --> DB[(PostgreSQL)]
  Bot --> Auth[Supabase]
  Navegador --> UI[Streamlit]
  UI --> Auth
  UI --> DB
  UI --> Graficos[Plotly / exportações]
```

## Componentes

O bot usa python-telegram-bot para receber mensagens, organiza respostas por domínio e usa um cliente OpenAI com base_url do DeepSeek. O nome do pacote não significa que a execução atual utiliza o serviço da OpenAI.

O aplicativo Streamlit autentica usuários no Supabase e consulta profiles para identificar papéis. O painel administrativo usa SQLAlchemy para acesso ao banco; o painel do participante utiliza o cliente Supabase autenticado.

## Limites de confiança

A service role é uma credencial privilegiada de servidor e não deve ser exposta em páginas ou exemplos preenchidos. O isolamento de dados depende também das políticas do banco; ocultar páginas por papel não substitui autorização no servidor.

Respostas podem ser transmitidas ao provedor de IA configurado. Demonstrações devem utilizar dados sintéticos. Consentimento coletado pela interface, por si só, não comprova conformidade ou validação científica.

## Reprodutibilidade

Os scripts SQL históricos não incluem toda a configuração exigida pelos módulos atuais, como profiles e políticas RLS. A instalação completa depende da preparação desse ambiente; veja SETUP.md.
