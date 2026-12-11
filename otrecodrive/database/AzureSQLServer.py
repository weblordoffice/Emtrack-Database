from sqlalchemy import create_engine, inspect
import pandas as pd

from otrecodrive.database.AbstractSQLServer import AbstractSQLServer


class AzureSQL(AbstractSQLServer):
    def __init__(self, database_server_name,
                 username,
                 password,
                 database,
                 mssql_driver='pymssql',
                 mssql_port=1433):
        # Azure specific stuff
        sql_host = '{0}.database.windows.net'.format(database_server_name)
        self.database_server_name = database_server_name

        AbstractSQLServer.__init__(self, sql_host,
                                   username,
                                   password,
                                   database,
                                   mssql_driver,
                                   mssql_port)

    def get_connection(self):
       # print("Running the connection string for Azure SQL Server")
        connection_string = 'mssql+{0}://{1}:{2}@{3}:{4}/{5}'.format(
            self.mssql_driver, '{0}@{1}'.format(self.mssql_user, self.database_server_name),
            self.mssql_pwd, self.mssql_host, self.mssql_port, self.mssql_db)

        engine = create_engine(connection_string)

        return engine
