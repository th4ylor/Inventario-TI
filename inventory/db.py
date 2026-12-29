import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from flask import g, current_app


def agora_utc():
    """Retorna a data e hora atuais em UTC no formato ISO 8601."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


ESQUEMA_BANCO = """
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, username TEXT NOT NULL COLLATE NOCASE UNIQUE,
 name TEXT NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL
 CHECK(role IN ('admin','operator','viewer')), active INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
 token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS login_limits (key TEXT PRIMARY KEY, attempts INTEGER NOT NULL, reset_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS nonces (nonce TEXT PRIMARY KEY, expires_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS locations (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, parent_id INTEGER REFERENCES locations(id), usable INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS categories (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
 active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)), created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS location_unique ON locations(COALESCE(parent_id,0), name COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS photos (
 id TEXT PRIMARY KEY, filename TEXT NOT NULL UNIQUE, actor TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analyses (
 photo_id TEXT PRIMARY KEY REFERENCES photos(id), status TEXT NOT NULL,
 started_at INTEGER NOT NULL, result TEXT, model TEXT NOT NULL, error TEXT
);
CREATE TABLE IF NOT EXISTS items (
 id INTEGER PRIMARY KEY, sku TEXT NOT NULL COLLATE NOCASE UNIQUE,
 name TEXT NOT NULL, category TEXT NOT NULL, manufacturer TEXT NOT NULL DEFAULT '',
 model TEXT NOT NULL DEFAULT '', specifications TEXT NOT NULL DEFAULT '',
 mode TEXT NOT NULL CHECK(mode IN ('bulk','individual')), unit TEXT NOT NULL DEFAULT 'un',
 minimum INTEGER NOT NULL DEFAULT 0 CHECK(minimum>=0), target INTEGER NOT NULL DEFAULT 0 CHECK(target>=minimum),
 photo_id TEXT REFERENCES photos(id), created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 photo_crop_x REAL NOT NULL DEFAULT 50 CHECK(photo_crop_x BETWEEN 0 AND 100),
 photo_crop_y REAL NOT NULL DEFAULT 50 CHECK(photo_crop_y BETWEEN 0 AND 100),
 photo_zoom REAL NOT NULL DEFAULT 1 CHECK(photo_zoom BETWEEN 1 AND 3),
 photo_crop_enabled INTEGER NOT NULL DEFAULT 0 CHECK(photo_crop_enabled IN (0,1))
);
CREATE TABLE IF NOT EXISTS item_photos (
 id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES items(id),
 photo_id TEXT NOT NULL REFERENCES photos(id), UNIQUE(item_id,photo_id)
);
CREATE TABLE IF NOT EXISTS balances (
 item_id INTEGER NOT NULL REFERENCES items(id), location_id INTEGER NOT NULL REFERENCES locations(id),
 quantity INTEGER NOT NULL CHECK(quantity>=0), PRIMARY KEY(item_id,location_id)
);
CREATE TABLE IF NOT EXISTS assets (
 id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES items(id),
 tag TEXT NOT NULL COLLATE NOCASE UNIQUE, serial TEXT COLLATE NOCASE UNIQUE,
 state TEXT NOT NULL CHECK(state IN ('available','in_use','maintenance','retired')),
 location_id INTEGER REFERENCES locations(id), assignee TEXT NOT NULL DEFAULT '',
 condition TEXT NOT NULL DEFAULT 'Não testado', due_date TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS loans (
 id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES items(id),
 quantity INTEGER NOT NULL CHECK(quantity>0), returned INTEGER NOT NULL DEFAULT 0 CHECK(returned>=0 AND returned<=quantity),
 assignee TEXT NOT NULL, due_date TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS movements (
 id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES items(id), asset_id INTEGER REFERENCES assets(id),
 kind TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
 source_id INTEGER REFERENCES locations(id), destination_id INTEGER REFERENCES locations(id),
 actor TEXT NOT NULL, actor_name TEXT NOT NULL, assignee TEXT NOT NULL DEFAULT '',
 reason TEXT NOT NULL, ticket_id INTEGER, created_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS movements_no_update BEFORE UPDATE ON movements BEGIN SELECT RAISE(ABORT,'Histórico imutável'); END;
CREATE TRIGGER IF NOT EXISTS movements_no_delete BEFORE DELETE ON movements BEGIN SELECT RAISE(ABORT,'Histórico imutável'); END;
CREATE TABLE IF NOT EXISTS alerts (
 id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES items(id),
 severity TEXT NOT NULL CHECK(severity IN ('low','empty')), available INTEGER NOT NULL,
 opened_at TEXT NOT NULL, resolved_at TEXT, acknowledged_by TEXT, acknowledged_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS alert_open ON alerts(item_id) WHERE resolved_at IS NULL;
CREATE TABLE IF NOT EXISTS deliveries (
 id INTEGER PRIMARY KEY, alert_id INTEGER NOT NULL REFERENCES alerts(id), severity TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sending','sent','failed','cancelled')),
 attempts INTEGER NOT NULL DEFAULT 0, locked_at INTEGER, sent_at TEXT, error TEXT,
 UNIQUE(alert_id,severity)
);
CREATE TABLE IF NOT EXISTS requests (
 actor TEXT NOT NULL, key TEXT NOT NULL, fingerprint TEXT NOT NULL, status INTEGER NOT NULL,
 response TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(actor,key)
);
CREATE TABLE IF NOT EXISTS audit (
 id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, subject TEXT NOT NULL,
 details TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS providers (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, contact TEXT NOT NULL DEFAULT '', service_type TEXT NOT NULL,
 usual_price TEXT NOT NULL DEFAULT '', rating INTEGER CHECK(rating IS NULL OR rating BETWEEN 1 AND 5),
 status TEXT NOT NULL DEFAULT 'unrated' CHECK(status IN ('recommended','unrated','not_recommended')),
 notes TEXT NOT NULL DEFAULT '', created_by TEXT NOT NULL, updated_by TEXT NOT NULL,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS provider_name ON providers(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS provider_service ON providers(service_type COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS movement_item ON movements(item_id,id DESC);
CREATE INDEX IF NOT EXISTS asset_item ON assets(item_id,state);
CREATE INDEX IF NOT EXISTS loan_item ON loans(item_id);
"""


def conectar_banco(caminho):
    """Abre o SQLite com chaves estrangeiras e espera por bloqueios curtos."""
    conexao = sqlite3.connect(caminho, timeout=15, isolation_level=None)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA foreign_keys=ON")
    conexao.execute("PRAGMA busy_timeout=15000")
    return conexao


def inicializar_banco(caminho):
    """Cria tabelas e índices e garante a localização inicial do inventário."""
    with closing(conectar_banco(caminho)) as conexao:
        versao = conexao.execute("PRAGMA user_version").fetchone()[0]
        if versao not in (0, 1, 2, 3, 4):
            raise RuntimeError("Versão de banco incompatível; não inicializado.")
        colunas_de_enquadramento = {
            "photo_crop_x",
            "photo_crop_y",
            "photo_zoom",
            "photo_crop_enabled",
        }
        if versao == 3:
            colunas_existentes = {
                coluna[1] for coluna in conexao.execute("PRAGMA table_info(items)")
            }
            if not colunas_de_enquadramento.issubset(colunas_existentes):
                raise RuntimeError("Esquema da versão 3 incompatível; não inicializado.")
        conexao.execute("PRAGMA journal_mode=WAL")
        conexao.executescript(ESQUEMA_BANCO)
        if versao < 2:
            # Remove o vínculo legado das capas; os registros e arquivos de fotos permanecem.
            conexao.execute("DROP TABLE IF EXISTS illustrations")
        if versao < 3:
            colunas_existentes = {
                coluna[1] for coluna in conexao.execute("PRAGMA table_info(items)")
            }
            definicoes_de_colunas = {
                "photo_crop_x": "REAL NOT NULL DEFAULT 50 CHECK(photo_crop_x BETWEEN 0 AND 100)",
                "photo_crop_y": "REAL NOT NULL DEFAULT 50 CHECK(photo_crop_y BETWEEN 0 AND 100)",
                "photo_zoom": "REAL NOT NULL DEFAULT 1 CHECK(photo_zoom BETWEEN 1 AND 3)",
                "photo_crop_enabled": "INTEGER NOT NULL DEFAULT 0 CHECK(photo_crop_enabled IN (0,1))",
            }
            for nome, definicao in definicoes_de_colunas.items():
                if nome not in colunas_existentes:
                    conexao.execute(f"ALTER TABLE items ADD COLUMN {nome} {definicao}")
        colunas_de_analise = {
            coluna[1] for coluna in conexao.execute("PRAGMA table_info(analyses)")
        }
        if "error" not in colunas_de_analise:
            conexao.execute("ALTER TABLE analyses ADD COLUMN error TEXT")
        if versao < 4:
            conexao.execute("PRAGMA user_version=4")
        conexao.executemany(
            "INSERT OR IGNORE INTO categories(name,created_at) VALUES(?,?)",
            [(nome, agora_utc()) for nome in (
                "Computadores", "Monitores", "Periféricos", "Rede", "Armazenamento",
                "Energia", "Impressão", "Telefonia e comunicação", "Cabos e adaptadores", "Outros"
            )],
        )
        conexao.execute(
            "INSERT INTO locations(name,parent_id,usable,created_at) "
            "SELECT 'Sala de TI',NULL,1,? WHERE NOT EXISTS (SELECT 1 FROM locations)",
            (agora_utc(),),
        )


def obter_banco():
    """Retorna a conexão SQLite associada à requisição atual do Flask."""
    if "db" not in g:
        g.db = conectar_banco(current_app.config["DATABASE"])
    return g.db


def fechar_banco(_=None):
    """Fecha a conexão da requisição ao encerrar o contexto do Flask."""
    conexao = g.pop("db", None)
    if conexao:
        conexao.close()


@contextmanager
def transacao(conexao=None):
    """Executa operações de escrita juntas e desfaz tudo se alguma falhar."""
    conexao = conexao or obter_banco()
    conexao.execute("BEGIN IMMEDIATE")
    try:
        yield conexao
        conexao.execute("COMMIT")
    except BaseException:
        conexao.execute("ROLLBACK")
        raise
