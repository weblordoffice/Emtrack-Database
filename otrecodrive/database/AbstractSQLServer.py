from abc import ABCMeta, abstractmethod

from sqlalchemy import create_engine, inspect
import pandas as pd
import time
from pathos.multiprocessing import ThreadPool


class AbstractSQLServer(object):
    __metaclass__ = ABCMeta

    def __init__(self, mssql_host,
                 username,
                 password,
                 database,
                 mssql_driver='pymssql',
                 mssql_port=1433):
        self.mssql_user = username
        self.mssql_pwd = password
        self.mssql_db = database
        self.mssql_host = mssql_host

        self.mssql_driver = mssql_driver
        self.mssql_port = mssql_port

        # Derived connection stuff
        self.mssql_host = mssql_host

        # Variables which will be set specifically using setup method
        self.data_engine = None
        self.database_inspector = None
        self.list_of_tables = None

    def setup(self):
        # Setup the connection engine and inspect the database
        self.data_engine = self.get_connection()
        self.database_inspector = inspect(self.data_engine)

        self.list_of_tables = self.get_list_of_tables()

    @abstractmethod
    def get_connection(self):
        """
        This function returns the sql alchemy engine to the database
        :return: 
        """
        pass

    def get_list_of_tables(self):
        """
        This function returns the list of tables in sql server
        :return: 
        """
        return list(self.database_inspector.get_table_names(schema='dbo'))

    def is_table_in_sqldb(self, table):
        """
        This function checks if the table exists in the sql database. 
        :param table: 
        :return: 
        """
        if table in self.database_inspector.get_table_names(schema='dbo'):
            return True
        else:
            print("ERROR: table not in the sqldb")
            return False

    def is_column_in_sql_table(self, table, columns):
        """
        This function checks if the requested columns are present in the table on sqldb
        :param table: 
        :param columns: 
        :return: 
        """
        if self.is_table_in_sqldb(table):

            # When inspecting a database using sqlalchemy, the columns names are in a dictionary under the key 'name'
            # Hence the below list comprehension to get the names.
            # Use intersection of sets to determine if all the elements in requested columns are present in the columns
            # in the table
            columns_in_table = [item['name'] for item in self.database_inspector.get_columns(table)]

            if not isinstance(columns, list):
                raise Exception('ERROR: Columns is not in a list')

            if len(list(set(columns).intersection(columns_in_table))) == len(columns):
                return True
            else:
                print("ERROR: columns not in table in the sqldb")
                return False
        else:
            return False

    def get_dataframe_from_sql(self, table, columns):
        """
        This function will read the sql table and return the dataframe with specific columns
        :param table: 
        :param columns: 
        :return: 
        """
        # Set up the inspector for the data engine, and check if the tables exists
        # If the table does not exist, throw and error out
        # If the table exists and the columns do not exist, then throw and error out
        if self.is_table_in_sqldb(table) and self.is_column_in_sql_table(table, columns):
            df = pd.read_sql_table(table_name=table, con=self.data_engine)

            return df[columns]
        else:
            # Getting in to this state means, that either the table is non existent or the columns no existent
            raise Exception(
                'ERROR: Cannot return the dataframe, either the table or the columns are not in the sqldb')

    def get_columns_in_table(self, table):
        """
        This function returns the columns in the sql table
        :param table: 
        :return: 
        """
        columns_in_table = [item['name'] for item in self.database_inspector.get_columns(table)]

        return columns_in_table

    def add_df_to_table(self, df, table, behavior='append'):
        df[:0].to_sql(table, self.data_engine, if_exists=behavior, index=False)
        columns = tuple(df.columns.values.tolist())
        df = [tuple(x) for x in df.values]
        print(table + ': ' + str(len(df)) + 'x' + str(len(df[0])), end=': ')
        now = time.time()
        workers = 5
        work_list = list(range((len(df) // 250) + 1))
        pool = ThreadPool(workers)

        def work(i):
            self.data_engine.execute("""BEGIN TRANSACTION;""")
            command = """INSERT INTO {0} {1} VALUES {2};""" \
                .format(table, str(columns).replace('\'', ''),
                        str(df[(i * 250):(i + 1) * 250]).replace('None', 'NULL')
                        .replace('nan', 'NULL')[1:-1]).replace(' \'', ' N\'').replace('(\'', '(N\'')
            self.data_engine.execute(command)
            self.data_engine.execute("""COMMIT TRANSACTION;""")

        pool.map(work, work_list)
        pool.close()
        pool.join()
        print(time.time() - now)
        return None
