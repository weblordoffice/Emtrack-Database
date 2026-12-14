"""
• Sql server:
○ Server: otr.database.windows.net
○ Database: otrmine1
○ Username: kranthi
○ Password: TheGoodyearTire1

"""

import pandas as pd

from otrecodrive.database.AzureSQLServer import AzureSQL


if __name__ == "__main__":
    print("Running OTR Eco Drive code")

    database_server_name = 'emtrackserver'
    mssql_user = 'em_sadmin'
    mssql_pwd = 'Good3113'
    mssql_db = 'EmTrackDB_Test'

    # Get the database instance to azure sql and setup the necessary db functions
    azure_sql_instance = AzureSQL(database_server_name,
                                  mssql_user,
                                  mssql_pwd,
                                  mssql_db)

    azure_sql_instance.setup()

    print(azure_sql_instance.get_list_of_tables())
    # print(azure_sql_instance.get_columns_in_table('pos_reports'))
