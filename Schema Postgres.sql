-- ==========================================
-- UUID no Postgres
-- ==========================================
CREATE EXTENSION IF NOT EXISTS pgcrypto; -- habilita gen_random_uuid()

-- ==========================================
-- LIMPAR ESTRUTURA ANTIGA (OPCIONAL)
-- ==========================================
DROP TABLE IF EXISTS escores CASCADE;
DROP TABLE IF EXISTS respostas CASCADE;
DROP TABLE IF EXISTS perguntas CASCADE;
DROP TABLE IF EXISTS sessoes CASCADE;
DROP TABLE IF EXISTS pacientes CASCADE;

-- ==========================================
-- TABELA PACIENTES (COM CONSENTIMENTO LGPD)
-- ==========================================
CREATE TABLE pacientes (
    paciente_id UUID PRIMARY KEY,
    telegram_chat_id BIGINT NOT NULL,
    nome_paciente VARCHAR(200) NULL,

    -- LGPD
    consentimento BOOLEAN NOT NULL,
    data_consentimento TIMESTAMPTZ NOT NULL,

    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    data_cadastro TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_pacientes_chatid ON pacientes(telegram_chat_id);

-- ==========================================
-- TABELA SESSOES
-- ==========================================
CREATE TABLE sessoes (
    sessao_id UUID PRIMARY KEY,
    paciente_id UUID NOT NULL,
    semana INT NOT NULL,
    data_coleta TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    origem VARCHAR(100) NULL,

    CONSTRAINT fk_sessao_paciente
        FOREIGN KEY (paciente_id)
        REFERENCES pacientes(paciente_id)
);

CREATE INDEX ix_sessoes_paciente ON sessoes(paciente_id);

-- ==========================================
-- TABELA PERGUNTAS
-- ==========================================
CREATE TABLE perguntas (
    pergunta_id UUID PRIMARY KEY,
    numero_pergunta INT NOT NULL,
    texto_pergunta TEXT NOT NULL,
    condicao VARCHAR(50) NOT NULL
);

CREATE INDEX ix_perguntas_numero ON perguntas(numero_pergunta);

-- ==========================================
-- TABELA RESPOSTAS
-- ==========================================
CREATE TABLE respostas (
    resposta_id UUID PRIMARY KEY,
    sessao_id UUID NOT NULL,
    pergunta_id UUID NOT NULL,
    resposta_texto TEXT NOT NULL,
    data_resposta TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_resposta_sessao
        FOREIGN KEY (sessao_id)
        REFERENCES sessoes(sessao_id),

    CONSTRAINT fk_resposta_pergunta
        FOREIGN KEY (pergunta_id)
        REFERENCES perguntas(pergunta_id)
);

CREATE INDEX ix_respostas_sessao ON respostas(sessao_id);

-- ==========================================
-- TABELA ESCORES
-- ==========================================
CREATE TABLE escores (
    escore_id UUID PRIMARY KEY,
    sessao_id UUID NOT NULL,
    dominio VARCHAR(50) NOT NULL,
    escore NUMERIC(4,2) NOT NULL,
    modelo VARCHAR(100) NULL,
    prompt_versao VARCHAR(100) NULL,
    data_calculo TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_escore_sessao
        FOREIGN KEY (sessao_id)
        REFERENCES sessoes(sessao_id)
);

CREATE INDEX ix_escores_sessao ON escores(sessao_id);

-- ==========================================
-- INSERIR AS 26 PERGUNTAS PADRAO
-- ==========================================
INSERT INTO perguntas (pergunta_id, numero_pergunta, texto_pergunta, condicao)
VALUES
(gen_random_uuid(), 1,  'Qual o seu nome completo?', 'Linha de base'),
(gen_random_uuid(), 2,  'Qual o salário do cargo que gostaria de trabalhar?', 'Linha de base'),
(gen_random_uuid(), 3,  'Quais habilidades você precisa para atuar no seu trabalho desejado?', 'Linha de base'),
(gen_random_uuid(), 4,  'Quais os seus pontos fracos como trabalhador?', 'Linha de base'),
(gen_random_uuid(), 5,  'Quais estratégias você tem usado para compensar cada um dos seus pontos fracos?', 'Linha de base'),
(gen_random_uuid(), 6,  'Quais as leis de inclusão podem te ajudar?', 'Linha de base'),
(gen_random_uuid(), 7,  'Como ocorre a contratação na área desejada?', 'Linha de base'),

(gen_random_uuid(), 8,  'Das atividades profissionais que você já executou, quais se destacou?', 'Curiosidade'),
(gen_random_uuid(), 9,  'Quais pontos pessoais precisa melhorar?', 'Curiosidade'),
(gen_random_uuid(), 10, 'Em que tipos de trabalho poderia se adaptar?', 'Curiosidade'),
(gen_random_uuid(), 11, 'Qual a formação necessária?', 'Curiosidade'),
(gen_random_uuid(), 12, 'Quais requisitos de experiência são necessários?', 'Curiosidade'),
(gen_random_uuid(), 13, 'Quais estratégias pode utilizar para compensar dificuldades?', 'Curiosidade'),
(gen_random_uuid(), 14, 'Quais leis de inclusão podem ajudar nessas vagas?', 'Curiosidade'),

(gen_random_uuid(), 15, 'Como costuma ocorrer a contratação na área?', 'Controle'),
(gen_random_uuid(), 16, 'Liste habilidades necessárias para ser um bom profissional.', 'Controle'),
(gen_random_uuid(), 17, 'Qual formação mínima necessária?', 'Controle'),
(gen_random_uuid(), 18, 'Descreva suas dificuldades como trabalhador.', 'Controle'),
(gen_random_uuid(), 19, 'Escreva estratégias para cada dificuldade.', 'Controle'),
(gen_random_uuid(), 20, 'Pesquise uma lei de inclusão que pode ajudar.', 'Controle'),

(gen_random_uuid(), 21, 'Como pessoas da área costumam conseguir trabalho?', 'Preocupação'),
(gen_random_uuid(), 22, 'Quais empresas oferecem vagas nessa área?', 'Preocupação'),
(gen_random_uuid(), 23, 'Conhece alguém que pode indicar vaga?', 'Preocupação'),
(gen_random_uuid(), 24, 'Liste conhecimentos necessários para atuar.', 'Preocupação'),
(gen_random_uuid(), 25, 'Qual formação necessária nessa área?', 'Preocupação'),
(gen_random_uuid(), 26, 'Pesquise uma lei estadual de inclusão.', 'Preocupação');