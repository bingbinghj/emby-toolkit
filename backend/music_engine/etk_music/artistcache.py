"""复用独立音乐引擎的 SQLite，保存 MP 艺人规范名映射。"""
from contextlib import contextmanager

from .artistnames import MusicArtistAliasRecord, music_artist_alias_key
from .cache import connection


class ArtistAliasRepository:
    @staticmethod
    @contextmanager
    def _database():
        with connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS artist_aliases (
                musicbrainz_artist_id TEXT, canonical_name TEXT, alias_name TEXT, alias_key TEXT,
                alias_locale TEXT, alias_type TEXT, alias_primary INTEGER, display_name TEXT,
                PRIMARY KEY(musicbrainz_artist_id, alias_key))""")
            db.execute("CREATE INDEX IF NOT EXISTS artist_alias_key ON artist_aliases(alias_key)")
            yield db

    def _find(self, column, value):
        with self._database() as db:
            rows = db.execute(f"SELECT * FROM artist_aliases WHERE {column}=?", (value,)).fetchall()
        return [MusicArtistAliasRecord(*row[:6], bool(row[6]) if row[6] is not None else None, row[7]) for row in rows]

    def find_by_artist_id(self, artist_id):
        return self._find("musicbrainz_artist_id", artist_id)

    def find_by_alias_key(self, alias_key):
        return self._find("alias_key", alias_key)

    def save_artist(self, artist_id, canonical_name, names, aliases=()):
        if not artist_id or not canonical_name:
            return
        entries = {music_artist_alias_key(alias.name): (alias.name.strip(), alias.locale, alias.alias_type, alias.primary)
                   for alias in aliases if alias.name and music_artist_alias_key(alias.name)}
        for name in [canonical_name, *names]:
            if name and (key := music_artist_alias_key(name)):
                entries.setdefault(key, (name.strip(), None, None, None))
        with self._database() as db:
            db.execute("UPDATE artist_aliases SET canonical_name=? WHERE musicbrainz_artist_id=?", (canonical_name, artist_id))
            for key, (name, locale, alias_type, primary) in entries.items():
                db.execute("""INSERT INTO artist_aliases VALUES(?,?,?,?,?,?,?,NULL)
                    ON CONFLICT(musicbrainz_artist_id,alias_key) DO UPDATE SET
                    canonical_name=excluded.canonical_name, alias_name=excluded.alias_name,
                    alias_locale=coalesce(excluded.alias_locale,artist_aliases.alias_locale),
                    alias_type=coalesce(excluded.alias_type,artist_aliases.alias_type),
                    alias_primary=coalesce(excluded.alias_primary,artist_aliases.alias_primary)""",
                    (artist_id, canonical_name, name, key, locale, alias_type, primary))
