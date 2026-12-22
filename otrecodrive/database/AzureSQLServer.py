import ipaddress

from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from otrecodrive.database.AbstractSQLServer import AbstractSQLServer


def _parse_server_and_port(server_value: str, default_port: int = 1433) -> tuple[str, int]:
    raw = str(server_value).strip()
    port = default_port
    if ',' in raw:
        host_part, port_part = raw.rsplit(',', 1)
        raw = host_part.strip()
        if port_part.strip().isdigit():
            port = int(port_part.strip())
    elif ':' in raw and not raw.startswith('['):
        host_part, port_part = raw.rsplit(':', 1)
        if port_part.strip().isdigit():
            raw = host_part.strip()
            port = int(port_part.strip())
    return raw, port


def _is_direct_host(host: str) -> bool:
    if '.' in host or '\\' in host or host.lower() == 'localhost':
        return True
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _find_best_sql_odbc_driver() -> str | None:
    try:
        import pyodbc
    except Exception:
        return None
    try:
        installed = set(pyodbc.drivers())
    except Exception:
        return None
    preferred = (
        'ODBC Driver 17 for SQL Server',
        'ODBC Driver 13 for SQL Server',
        'SQL Server Native Client 11.0',
        'ODBC Driver 18 for SQL Server',
        'SQL Server',
    )
    for name in preferred:
        if name in installed:
            return name
    return None


class AzureSQL(AbstractSQLServer):
    """Unified SQL Server connector supporting both Azure SQL Cloud and Direct / Local SQL Server."""

    def __init__(self, database_server_name,
                 username,
                 password,
                 database,
                 mssql_driver='auto',
                 mssql_port=1433,
                 connection_mode='auto'):
        host, parsed_port = _parse_server_and_port(str(database_server_name), mssql_port)
        mode = str(connection_mode or 'auto').strip().lower()
        self.connection_mode = mode

        req_driver = str(mssql_driver or 'auto').strip().lower()
        self._odbc_driver = _find_best_sql_odbc_driver()
        if req_driver == 'auto':
            resolved_driver = 'pyodbc' if self._odbc_driver else 'pymssql'
        else:
            resolved_driver = req_driver

        if mode in ('sql', 'direct', 'local', 'sql_server'):
            self.direct_host = True
            self.is_azure_mode = False
            sql_host = host
            self.database_server_name = host
        elif mode == 'azure':
            self.is_azure_mode = True
            if host.lower().endswith('.database.windows.net'):
                sql_host = host
                self.database_server_name = host[:-len('.database.windows.net')]
                self.direct_host = False
            elif _is_direct_host(host):
                sql_host = host
                self.database_server_name = host
                self.direct_host = True
            else:
                sql_host = '{0}.database.windows.net'.format(host)
                self.database_server_name = host
                self.direct_host = False
        else:
            # Auto-detect: IP/FQDN/localhost/instance -> Direct SQL Server; single prefix -> Azure SQL
            if _is_direct_host(host):
                sql_host = host
                self.database_server_name = (
                    host[:-len('.database.windows.net')]
                    if host.lower().endswith('.database.windows.net')
                    else host
                )
                self.direct_host = not host.lower().endswith('.database.windows.net')
                self.is_azure_mode = host.lower().endswith('.database.windows.net')
            else:
                sql_host = '{0}.database.windows.net'.format(host)
                self.database_server_name = host
                self.direct_host = False
                self.is_azure_mode = True

        AbstractSQLServer.__init__(self, sql_host,
                                   str(username).strip(),
                                   str(password),
                                   str(database).strip(),
                                   resolved_driver,
                                   parsed_port)

    def get_connection(self):
        if not self.mssql_host or not self.mssql_user or not self.mssql_db:
            raise ValueError("Server host, username, and database name are required.")

        if not self.direct_host and '@' not in self.mssql_user:
            login_user = '{0}@{1}'.format(self.mssql_user, self.database_server_name)
        else:
            login_user = self.mssql_user

        drv_lower = str(self.mssql_driver).lower()
        if drv_lower == 'pyodbc':
            odbc_drv = self._odbc_driver or _find_best_sql_odbc_driver() or 'ODBC Driver 17 for SQL Server'
            url = URL.create(
                'mssql+pyodbc',
                username=login_user,
                password=self.mssql_pwd,
                host=self.mssql_host,
                port=self.mssql_port,
                database=self.mssql_db,
                query={
                    'driver': odbc_drv,
                    'TrustServerCertificate': 'yes',
                },
            )
            connect_args = {'timeout': 20}
        else:
            url = URL.create(
                'mssql+{0}'.format(self.mssql_driver),
                username=login_user,
                password=self.mssql_pwd,
                host=self.mssql_host,
                port=self.mssql_port,
                database=self.mssql_db,
            )
            connect_args = {'login_timeout': 15, 'timeout': 120} if drv_lower == 'pymssql' else {}

        return create_engine(
            url,
            pool_pre_ping=True,
            pool_recycle=1800,
            pool_size=2,
            max_overflow=3,
            connect_args=connect_args,
        )
