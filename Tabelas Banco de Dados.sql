/* ==========================================
   LIMPAR ESTRUTURA ANTIGA (OPCIONAL)
   ========================================== */

IF OBJECT_ID('escores', 'U') IS NOT NULL DROP TABLE escores;
IF OBJECT_ID('respostas', 'U') IS NOT NULL DROP TABLE respostas;
IF OBJECT_ID('perguntas', 'U') IS NOT NULL DROP TABLE perguntas;
IF OBJECT_ID('sessoes', 'U') IS NOT NULL DROP TABLE sessoes;
IF OBJECT_ID('pacientes', 'U') IS NOT NULL DROP TABLE pacientes;


/* ==========================================
   TABELA PACIENTES (COM CONSENTIMENTO LGPD)
   ========================================== */

CREATE TABLE pacientes (
    paciente_id UNIQUEIDENTIFIER PRIMARY KEY,
    telegram_chat_id BIGINT NOT NULL,
    nome_paciente NVARCHAR(200) NULL,

    -- LGPD
    consentimento BIT NOT NULL,
    data_consentimento DATETIME2 NOT NULL,

    ativo BIT NOT NULL DEFAULT 1,
    data_cadastro DATETIME2 NOT NULL DEFAULT SYSDATETIME()
);

CREATE INDEX IX_pacientes_chatid ON pacientes(telegram_chat_id);


/* ==========================================
   TABELA SESSÕES
   ========================================== */

CREATE TABLE sessoes (
    sessao_id UNIQUEIDENTIFIER PRIMARY KEY,
    paciente_id UNIQUEIDENTIFIER NOT NULL,
    semana INT NOT NULL,
    data_coleta DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    origem NVARCHAR(100) NULL,

    CONSTRAINT FK_sessao_paciente
        FOREIGN KEY (paciente_id)
        REFERENCES pacientes(paciente_id)
);

CREATE INDEX IX_sessoes_paciente ON sessoes(paciente_id);


/* ==========================================
   TABELA PERGUNTAS
   ========================================== */

CREATE TABLE perguntas (
    pergunta_id UNIQUEIDENTIFIER PRIMARY KEY,
    numero_pergunta INT NOT NULL,
    texto_pergunta NVARCHAR(MAX) NOT NULL,
    condicao NVARCHAR(50) NOT NULL
);

CREATE INDEX IX_perguntas_numero ON perguntas(numero_pergunta);


/* ==========================================
   TABELA RESPOSTAS
   ========================================== */

CREATE TABLE respostas (
    resposta_id UNIQUEIDENTIFIER PRIMARY KEY,
    sessao_id UNIQUEIDENTIFIER NOT NULL,
    pergunta_id UNIQUEIDENTIFIER NOT NULL,
    resposta_texto NVARCHAR(MAX) NOT NULL,
    data_resposta DATETIME2 NOT NULL DEFAULT SYSDATETIME(),

    CONSTRAINT FK_resposta_sessao
        FOREIGN KEY (sessao_id)
        REFERENCES sessoes(sessao_id),

    CONSTRAINT FK_resposta_pergunta
        FOREIGN KEY (pergunta_id)
        REFERENCES perguntas(pergunta_id)
);

CREATE INDEX IX_respostas_sessao ON respostas(sessao_id);


/* ==========================================
   TABELA ESCORES
   ========================================== */

CREATE TABLE escores (
    escore_id UNIQUEIDENTIFIER PRIMARY KEY,
    sessao_id UNIQUEIDENTIFIER NOT NULL,
    dominio NVARCHAR(50) NOT NULL,
    escore DECIMAL(4,2) NOT NULL,
    modelo NVARCHAR(100) NULL,
    prompt_versao NVARCHAR(100) NULL,
    data_calculo DATETIME2 NOT NULL DEFAULT SYSDATETIME(),

    CONSTRAINT FK_escore_sessao
        FOREIGN KEY (sessao_id)
        REFERENCES sessoes(sessao_id)
);

CREATE INDEX IX_escores_sessao ON escores(sessao_id);


/* ==========================================
   INSERIR AS 26 PERGUNTAS PADRÃO
   ========================================== */

INSERT INTO perguntas (pergunta_id, numero_pergunta, texto_pergunta, condicao)
VALUES
(NEWID(), 1, N'Qual o seu nome completo?', N'Linha de base'),
(NEWID(), 2, N'Qual o salário do cargo que gostaria de trabalhar?', N'Linha de base'),
(NEWID(), 3, N'Quais habilidades você precisa para atuar no seu trabalho desejado?', N'Linha de base'),
(NEWID(), 4, N'Quais os seus pontos fracos como trabalhador?', N'Linha de base'),
(NEWID(), 5, N'Quais estratégias você tem usado para compensar cada um dos seus pontos fracos?', N'Linha de base'),
(NEWID(), 6, N'Quais as leis de inclusão podem te ajudar?', N'Linha de base'),
(NEWID(), 7, N'Como ocorre a contratação na área desejada?', N'Linha de base'),

(NEWID(), 8, N'Das atividades profissionais que você já executou, quais se destacou?', N'Curiosidade'),
(NEWID(), 9, N'Quais pontos pessoais precisa melhorar?', N'Curiosidade'),
(NEWID(), 10, N'Em que tipos de trabalho poderia se adaptar?', N'Curiosidade'),
(NEWID(), 11, N'Qual a formação necessária?', N'Curiosidade'),
(NEWID(), 12, N'Quais requisitos de experiência são necessários?', N'Curiosidade'),
(NEWID(), 13, N'Quais estratégias pode utilizar para compensar dificuldades?', N'Curiosidade'),
(NEWID(), 14, N'Quais leis de inclusão podem ajudar nessas vagas?', N'Curiosidade'),

(NEWID(), 15, N'Como costuma ocorrer a contratação na área?', N'Controle'),
(NEWID(), 16, N'Liste habilidades necessárias para ser um bom profissional.', N'Controle'),
(NEWID(), 17, N'Qual formação mínima necessária?', N'Controle'),
(NEWID(), 18, N'Descreva suas dificuldades como trabalhador.', N'Controle'),
(NEWID(), 19, N'Escreva estratégias para cada dificuldade.', N'Controle'),
(NEWID(), 20, N'Pesquise uma lei de inclusão que pode ajudar.', N'Controle'),

(NEWID(), 21, N'Como pessoas da área costumam conseguir trabalho?', N'Preocupação'),
(NEWID(), 22, N'Quais empresas oferecem vagas nessa área?', N'Preocupação'),
(NEWID(), 23, N'Conhece alguém que pode indicar vaga?', N'Preocupação'),
(NEWID(), 24, N'Liste conhecimentos necessários para atuar.', N'Preocupação'),
(NEWID(), 25, N'Qual formação necessária nessa área?', N'Preocupação'),
(NEWID(), 26, N'Pesquise uma lei estadual de inclusão.', N'Preocupação');