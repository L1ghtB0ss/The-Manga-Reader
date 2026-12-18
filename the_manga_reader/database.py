import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager


class Database:
    """Acceso SQLite de The Manga Reader, compatible con la base existente."""

    SORT_FIELDS = {
        "title": "fm.title COLLATE NOCASE",
        "author": "fm.author COLLATE NOCASE",
        "created_at": "fm.created_at",
        "progress": "progress_percent",
    }

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.db_path, timeout=15)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 15000")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    # --------------------------------------------------
    # INICIALIZACIÓN Y MIGRACIONES NO DESTRUCTIVAS
    # --------------------------------------------------

    def initialize(self):
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS manga (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    original_title TEXT DEFAULT '',
                    author TEXT DEFAULT '',
                    artist TEXT DEFAULT '',
                    publisher TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'planned',
                    auto_status INTEGER NOT NULL DEFAULT 1,
                    cover_path TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS volumes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    manga_id INTEGER NOT NULL,
                    volume_number TEXT DEFAULT '',
                    title TEXT DEFAULT '',
                    cbz_path TEXT DEFAULT '',
                    cover_path TEXT DEFAULT '',
                    added_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (manga_id) REFERENCES manga(id) ON DELETE CASCADE
                )
            """)

            manga_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(manga)")
            }
            if "is_favorite" not in manga_columns:
                conn.execute("ALTER TABLE manga ADD COLUMN is_favorite INTEGER NOT NULL DEFAULT 0")
            if "auto_status" not in manga_columns:
                # Las bibliotecas existentes reciben la automatización activada
                # por defecto, sin modificar sus estados actuales durante la migración.
                conn.execute(
                    "ALTER TABLE manga ADD COLUMN auto_status INTEGER NOT NULL DEFAULT 1"
                )

            volume_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(volumes)")
            }
            if "cbz_path" not in volume_columns:
                conn.execute("ALTER TABLE volumes ADD COLUMN cbz_path TEXT DEFAULT ''")
            if "last_page" not in volume_columns:
                conn.execute("ALTER TABLE volumes ADD COLUMN last_page INTEGER NOT NULL DEFAULT 0")
            if "total_pages" not in volume_columns:
                conn.execute("ALTER TABLE volumes ADD COLUMN total_pages INTEGER NOT NULL DEFAULT 0")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS volume_bookmarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    volume_id INTEGER NOT NULL,
                    page_index INTEGER NOT NULL CHECK(page_index >= 0),
                    name TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (volume_id) REFERENCES volumes(id) ON DELETE CASCADE
                )
            """)

            # Índices para filtros, joins, ordenamiento y paginación.
            conn.execute("CREATE INDEX IF NOT EXISTS idx_manga_status ON manga(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_manga_favorite ON manga(is_favorite)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_manga_status_favorite ON manga(status, is_favorite)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_manga_title_nocase ON manga(title COLLATE NOCASE)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_manga_author_nocase ON manga(author COLLATE NOCASE)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_volumes_manga_id ON volumes(manga_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_volumes_manga_number ON volumes(manga_id, CAST(volume_number AS INTEGER), volume_number)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_volume_bookmarks_volume_page ON volume_bookmarks(volume_id, page_index, id)")

    # --------------------------------------------------
    # HELPERS
    # --------------------------------------------------

    @staticmethod
    def _positive_id(value, label="identificador"):
        try:
            value = int(value)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"El {label} no es válido.")
        if value <= 0:
            raise ValueError(f"El {label} no es válido.")
        return value

    @staticmethod
    def normalize_path(file_path):
        if not file_path:
            return ""
        return os.path.normcase(os.path.abspath(os.path.expanduser(str(file_path))))

    @staticmethod
    def _volume_stats_cte():
        """Estadísticas agregadas por manga; los tomos sin empezar cuentan como 0%."""
        return """
            volume_stats AS (
                SELECT
                    v.manga_id,
                    COUNT(*) AS volume_count,
                    SUM(
                        CASE WHEN COALESCE(v.total_pages, 0) > 0 THEN
                            MIN(
                                MAX(COALESCE(v.last_page, 0) + 1, 0),
                                v.total_pages
                            )
                        ELSE 0 END
                    ) AS pages_read,
                    SUM(
                        CASE WHEN COALESCE(v.total_pages, 0) > 0
                            THEN v.total_pages
                        ELSE 0 END
                    ) AS pages_total,
                    SUM(
                        CASE WHEN COALESCE(v.total_pages, 0) > 0 THEN
                            1.0 * MIN(
                                MAX(COALESCE(v.last_page, 0) + 1, 0),
                                v.total_pages
                            ) / v.total_pages
                        ELSE 0 END
                    ) AS volume_progress_sum
                FROM volumes v
                INNER JOIN filtered_manga fm ON fm.id = v.manga_id
                GROUP BY v.manga_id
            )
        """

    # --------------------------------------------------
    # MANGAS / BIBLIOTECA
    # --------------------------------------------------

    def list_manga(
        self, query="", favorites_only=False, status=None,
        sort_by="title", descending=False
    ):
        """Lista mangas filtrando y ordenando en SQLite.

        Conserva los argumentos antiguos list_manga(query, favorites_only).
        """
        query = (query or "").strip()
        sort_column = self.SORT_FIELDS.get(str(sort_by), "fm.title COLLATE NOCASE")
        direction = "DESC" if bool(descending) else "ASC"
        search_pattern = f"%{query}%"

        where = []
        params = []
        if query:
            where.append("""(
                manga.title LIKE ? COLLATE NOCASE OR
                manga.original_title LIKE ? COLLATE NOCASE OR
                manga.author LIKE ? COLLATE NOCASE OR
                manga.artist LIKE ? COLLATE NOCASE
            )""")
            params.extend([search_pattern] * 4)
        if favorites_only:
            where.append("manga.is_favorite = 1")
        if status:
            where.append("manga.status = ?")
            params.append(str(status))

        where_sql = " AND ".join(where) if where else "1 = 1"
        # La CTE filtra primero; las estadísticas se calculan solo para los
        # mangas visibles, no para toda la tabla volumes.
        sql = f"""
            WITH filtered_manga AS (
                SELECT manga.*
                FROM manga
                WHERE {where_sql}
            ),
            {self._volume_stats_cte()}
            SELECT
                fm.*,
                COALESCE(vs.volume_count, 0) AS volume_count,
                COALESCE(vs.pages_read, 0) AS pages_read,
                COALESCE(vs.pages_total, 0) AS pages_total,
                CASE WHEN COALESCE(vs.volume_count, 0) > 0
                    THEN ROUND(
                        100.0 * COALESCE(vs.volume_progress_sum, 0) /
                        vs.volume_count,
                        2
                    )
                    ELSE 0 END AS progress_percent
            FROM filtered_manga fm
            LEFT JOIN volume_stats vs ON vs.manga_id = fm.id
            ORDER BY {sort_column} {direction}, fm.id ASC
        """

        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(row) for row in rows]

    def list_favorites(self, query="", sort_by="title", descending=False):
        return self.list_manga(
            query=query, favorites_only=True,
            sort_by=sort_by, descending=descending
        )

    def get_manga(self, manga_id):
        manga_id = self._positive_id(manga_id, "identificador del manga")
        with self.connect() as conn:
            row = conn.execute("""
                SELECT manga.*,
                    (SELECT COUNT(*) FROM volumes WHERE volumes.manga_id = manga.id) AS volume_count
                FROM manga WHERE manga.id = ?
            """, (manga_id,)).fetchone()
            return dict(row) if row else None

    def add_manga(self, values):
        title = str(values.get("title", "")).strip()
        if not title:
            raise ValueError("El título del manga es obligatorio.")

        auto_status = 1 if values.get("auto_status", True) else 0
        # Un manga recién creado todavía no tiene tomos: si la automatización
        # está activa, comienza En pausa. En modo manual se respeta el selector.
        status = "paused" if auto_status else values.get("status", "planned")

        with self.connect() as conn:
            cursor = conn.execute("""
                INSERT INTO manga (
                    title, original_title, author, artist, publisher,
                    description, status, auto_status, cover_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                title, values.get("original_title", ""),
                values.get("author", ""), values.get("artist", ""),
                values.get("publisher", ""), values.get("description", ""),
                status, auto_status, values.get("cover_path", "")
            ))
            return cursor.lastrowid

    def update_manga(self, manga_id, values):
        manga_id = self._positive_id(manga_id, "identificador del manga")
        title = str(values.get("title", "")).strip()
        if not title:
            raise ValueError("El título del manga es obligatorio.")

        auto_status = 1 if values.get("auto_status", True) else 0

        with self.connect() as conn:
            current = conn.execute(
                "SELECT status FROM manga WHERE id = ?", (manga_id,)
            ).fetchone()
            if current is None:
                raise ValueError("No se encontró el manga que intentas modificar.")

            if auto_status:
                stats = conn.execute("""
                    SELECT
                        COUNT(*) AS volume_count,
                        COALESCE(SUM(CASE WHEN COALESCE(last_page, 0) > 0
                            THEN 1 ELSE 0 END), 0) AS started_count
                    FROM volumes
                    WHERE manga_id = ?
                """, (manga_id,)).fetchone()
                if int(stats["volume_count"] or 0) == 0:
                    status = "paused"
                elif int(stats["started_count"] or 0) > 0 or current["status"] == "reading":
                    status = "reading"
                else:
                    status = "planned"
            else:
                status = values.get("status", "planned")

            cursor = conn.execute("""
                UPDATE manga SET
                    title = ?, original_title = ?, author = ?, artist = ?,
                    publisher = ?, description = ?, status = ?, auto_status = ?,
                    cover_path = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                title, values.get("original_title", ""),
                values.get("author", ""), values.get("artist", ""),
                values.get("publisher", ""), values.get("description", ""),
                status, auto_status, values.get("cover_path", ""), manga_id
            ))
            if cursor.rowcount == 0:
                raise ValueError("No se encontró el manga que intentas modificar.")

    # --------------------------------------------------
    # FAVORITOS Y CONTADORES
    # --------------------------------------------------

    def set_manga_favorite(self, manga_id, is_favorite):
        manga_id = self._positive_id(manga_id, "identificador del manga")
        with self.connect() as conn:
            cursor = conn.execute(
                "UPDATE manga SET is_favorite = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (1 if is_favorite else 0, manga_id)
            )
            if cursor.rowcount == 0:
                raise ValueError("No se encontró el manga para modificar sus favoritos.")

    def is_manga_favorite(self, manga_id):
        manga_id = self._positive_id(manga_id, "identificador del manga")
        with self.connect() as conn:
            row = conn.execute("SELECT is_favorite FROM manga WHERE id = ?", (manga_id,)).fetchone()
            return bool(row["is_favorite"]) if row else False

    def count_favorites(self):
        with self.connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM manga WHERE is_favorite = 1").fetchone()[0]

    def count_manga(self, status=None):
        with self.connect() as conn:
            if status is None:
                return conn.execute("SELECT COUNT(*) FROM manga").fetchone()[0]
            return conn.execute(
                "SELECT COUNT(*) FROM manga WHERE status = ?",
                (str(status),)
            ).fetchone()[0]

    def get_library_counts(self):
        """Obtiene los contadores del menú lateral con una sola consulta."""
        with self.connect() as conn:
            row = conn.execute("""
                SELECT
                    COUNT(*) AS total,
                    COALESCE(SUM(CASE WHEN status = 'reading' THEN 1 ELSE 0 END), 0)
                        AS reading,
                    COALESCE(SUM(CASE WHEN is_favorite = 1 THEN 1 ELSE 0 END), 0)
                        AS favorites
                FROM manga
            """).fetchone()

            return {
                "total": int(row["total"] or 0),
                "reading": int(row["reading"] or 0),
                "favorites": int(row["favorites"] or 0),
            }

    # --------------------------------------------------
    # TOMOS
    # --------------------------------------------------

    def add_volume(self, manga_id, values):
        manga_id = self._positive_id(manga_id, "identificador del manga")
        cbz_path = values.get("cbz_path", "") or ""
        normalized_path = self.normalize_path(cbz_path)
        with self.connect() as conn:
            manga = conn.execute(
                "SELECT auto_status FROM manga WHERE id = ?", (manga_id,)
            ).fetchone()
            if manga is None:
                raise ValueError("No se encontró el manga al que quieres añadir el tomo.")
            if normalized_path:
                existing = conn.execute(
                    "SELECT cbz_path FROM volumes WHERE manga_id = ? AND cbz_path != ''",
                    (manga_id,)
                ).fetchall()
                if any(self.normalize_path(row["cbz_path"]) == normalized_path for row in existing):
                    raise ValueError("Este archivo ya está importado en este manga.")
            cursor = conn.execute("""
                INSERT INTO volumes (manga_id, volume_number, title, cbz_path, cover_path)
                VALUES (?, ?, ?, ?, ?)
            """, (
                manga_id, values.get("volume_number", ""),
                values.get("title", ""), cbz_path, values.get("cover_path", "")
            ))

            # La llegada de uno o varios tomos deja el manga Pendiente,
            # siempre que el usuario no haya desactivado la automatización.
            if bool(manga["auto_status"]):
                conn.execute("""
                    UPDATE manga
                    SET status = 'planned', updated_at = CURRENT_TIMESTAMP
                    WHERE id = ? AND auto_status = 1
                """, (manga_id,))

            return cursor.lastrowid

    def volume_path_exists(self, manga_id, cbz_path):
        manga_id = self._positive_id(manga_id, "identificador del manga")
        normalized_path = self.normalize_path(cbz_path)
        if not normalized_path:
            return False
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT cbz_path FROM volumes WHERE manga_id = ? AND cbz_path != ''",
                (manga_id,)
            ).fetchall()
            return any(self.normalize_path(row["cbz_path"]) == normalized_path for row in rows)

    def list_volumes(self, manga_id, limit=None, offset=0):
        manga_id = self._positive_id(manga_id, "identificador del manga")
        with self.connect() as conn:
            sql = "SELECT * FROM volumes WHERE manga_id = ? ORDER BY CAST(volume_number AS INTEGER), volume_number, id"
            params = [manga_id]
            if limit is not None:
                try:
                    limit = max(1, int(limit))
                    offset = max(0, int(offset))
                except (TypeError, ValueError, OverflowError):
                    raise ValueError("El límite o desplazamiento de tomos no es válido.")
                sql += " LIMIT ? OFFSET ?"
                params.extend((limit, offset))
            return [dict(row) for row in conn.execute(sql, params).fetchall()]

    def update_volume_cover(self, volume_id, cover_path):
        volume_id = self._positive_id(volume_id, "identificador del tomo")
        with self.connect() as conn:
            cursor = conn.execute("UPDATE volumes SET cover_path = ? WHERE id = ?", (cover_path or "", volume_id))
            if cursor.rowcount == 0:
                raise ValueError("No se encontró el tomo que intentas modificar.")

    def delete_volume(self, volume_id):
        volume_id = self._positive_id(volume_id, "identificador del tomo")
        with self.connect() as conn:
            volume = conn.execute(
                "SELECT manga_id, cover_path FROM volumes WHERE id = ?",
                (volume_id,)
            ).fetchone()
            if not volume:
                raise ValueError("No se encontró el tomo que intentas eliminar.")

            manga_id = int(volume["manga_id"])
            conn.execute("DELETE FROM volumes WHERE id = ?", (volume_id,))

            manga = conn.execute(
                "SELECT auto_status, status FROM manga WHERE id = ?",
                (manga_id,)
            ).fetchone()
            if manga and bool(manga["auto_status"]):
                stats = conn.execute("""
                    SELECT
                        COUNT(*) AS volume_count,
                        COALESCE(SUM(CASE WHEN COALESCE(last_page, 0) > 0
                            THEN 1 ELSE 0 END), 0) AS started_count
                    FROM volumes
                    WHERE manga_id = ?
                """, (manga_id,)).fetchone()

                if int(stats["volume_count"] or 0) == 0:
                    new_status = "paused"
                elif int(stats["started_count"] or 0) > 0 or manga["status"] == "reading":
                    new_status = "reading"
                else:
                    new_status = "planned"

                conn.execute("""
                    UPDATE manga
                    SET status = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ? AND auto_status = 1
                """, (new_status, manga_id))

            return volume["cover_path"] or ""

    def mark_manga_reading_if_automatic(self, manga_id):
        """Marca como Leyendo al abrir un tomo, solo en mangas automatizados."""
        manga_id = self._positive_id(manga_id, "identificador del manga")
        with self.connect() as conn:
            cursor = conn.execute("""
                UPDATE manga
                SET status = 'reading', updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND auto_status = 1
            """, (manga_id,))
            return cursor.rowcount > 0

    def update_volume_title(self, volume_id, title):
        volume_id = self._positive_id(volume_id, "identificador del tomo")
        title = (title or "").strip()
        if not title:
            raise ValueError("El nombre del tomo no puede estar vacío.")
        with self.connect() as conn:
            cursor = conn.execute("UPDATE volumes SET title = ? WHERE id = ?", (title, volume_id))
            if cursor.rowcount == 0:
                raise ValueError("No se encontró el tomo que intentas renombrar.")

    # --------------------------------------------------
    # PROGRESO
    # --------------------------------------------------

    def update_volume_progress(self, volume_id, last_page, total_pages):
        volume_id = self._positive_id(volume_id, "identificador del tomo")
        try:
            last_page = max(0, int(last_page))
            total_pages = max(0, int(total_pages))
        except (TypeError, ValueError, OverflowError):
            raise ValueError("El progreso de lectura no es válido.")
        if total_pages > 0:
            last_page = min(last_page, total_pages - 1)
        with self.connect() as conn:
            cursor = conn.execute(
                "UPDATE volumes SET last_page = ?, total_pages = ? WHERE id = ?",
                (last_page, total_pages, volume_id)
            )
            if cursor.rowcount == 0:
                raise ValueError("No se encontró el tomo para guardar su progreso.")

    # --------------------------------------------------
    # MARCADORES
    # --------------------------------------------------

    def add_volume_bookmark(self, volume_id, page_index, name):
        volume_id = self._positive_id(volume_id, "identificador del tomo")
        try:
            page_index = int(page_index)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("La página del marcador no es válida.")
        if page_index < 0:
            raise ValueError("La página del marcador no puede ser negativa.")
        name = (name or "").strip()
        if not name:
            raise ValueError("El nombre del marcador no puede estar vacío.")
        if len(name) > 120:
            raise ValueError("El nombre del marcador no puede superar 120 caracteres.")
        with self.connect() as conn:
            if not conn.execute("SELECT 1 FROM volumes WHERE id = ?", (volume_id,)).fetchone():
                raise ValueError("No se encontró el tomo al que pertenece el marcador.")
            cursor = conn.execute(
                "INSERT INTO volume_bookmarks (volume_id, page_index, name) VALUES (?, ?, ?)",
                (volume_id, page_index, name)
            )
            return cursor.lastrowid

    def list_volume_bookmarks(self, volume_id):
        volume_id = self._positive_id(volume_id, "identificador del tomo")
        with self.connect() as conn:
            rows = conn.execute("""
                SELECT id, volume_id, page_index, name, created_at
                FROM volume_bookmarks WHERE volume_id = ? ORDER BY page_index, id
            """, (volume_id,)).fetchall()
            return [dict(row) for row in rows]

    def rename_volume_bookmark(self, bookmark_id, name):
        bookmark_id = self._positive_id(bookmark_id, "identificador del marcador")
        name = (name or "").strip()
        if not name:
            raise ValueError("El nombre del marcador no puede estar vacío.")
        if len(name) > 120:
            raise ValueError("El nombre del marcador no puede superar 120 caracteres.")
        with self.connect() as conn:
            cursor = conn.execute("UPDATE volume_bookmarks SET name = ? WHERE id = ?", (name, bookmark_id))
            if cursor.rowcount == 0:
                raise ValueError("No se encontró el marcador que intentas modificar.")

    def delete_volume_bookmark(self, bookmark_id):
        bookmark_id = self._positive_id(bookmark_id, "identificador del marcador")
        with self.connect() as conn:
            cursor = conn.execute("DELETE FROM volume_bookmarks WHERE id = ?", (bookmark_id,))
            if cursor.rowcount == 0:
                raise ValueError("No se encontró el marcador que intentas eliminar.")

    # --------------------------------------------------
    # PORTADAS Y ELIMINACIÓN
    # --------------------------------------------------

    def is_cover_referenced(self, cover_path):
        if not cover_path:
            return False
        with self.connect() as conn:
            row = conn.execute("""
                SELECT EXISTS(SELECT 1 FROM manga WHERE cover_path = ?)
                    OR EXISTS(SELECT 1 FROM volumes WHERE cover_path = ?) AS is_referenced
            """, (cover_path, cover_path)).fetchone()
            return bool(row["is_referenced"])

    def delete_manga(self, manga_id):
        manga_id = self._positive_id(manga_id, "identificador del manga")
        with self.connect() as conn:
            manga = conn.execute("SELECT cover_path FROM manga WHERE id = ?", (manga_id,)).fetchone()
            if not manga:
                raise ValueError("No se encontró el manga que intentas eliminar.")
            cover_paths = [manga["cover_path"]] if manga["cover_path"] else []
            volumes = conn.execute("SELECT cover_path FROM volumes WHERE manga_id = ?", (manga_id,)).fetchall()
            cover_paths.extend(row["cover_path"] for row in volumes if row["cover_path"])
            conn.execute("DELETE FROM manga WHERE id = ?", (manga_id,))
            return cover_paths
