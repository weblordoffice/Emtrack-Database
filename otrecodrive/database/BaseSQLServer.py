from sqlalchemy import create_engine, inspect
import pandas as pd
from otrecodrive.database.AbstractSQLServer import AbstractSQLServer


class BaseSQLServer(AbstractSQLServer):

    def get_connection(self):
        """
        This function returns the sql alchemy engine to the database
        :return: 
        """
        print("Running the connection string for Base SQL Server")

        connection_string = 'mssql+{0}://{1}:{2}@{3}:{4}/{5}'.format(
            self.mssql_driver, '{0}'.format(self.mssql_user),
            self.mssql_pwd, self.mssql_host, self.mssql_port, self.mssql_db)

        engine = create_engine(connection_string)

        return engine
