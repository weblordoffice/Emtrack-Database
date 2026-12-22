# AccessToCSV.py

"""
This is the "back-end" for our merger. It contains a class that is broadly used to convert manipulate and convert a
single Access database. Functions are available for diagnostics along with adding the database to Azure.

Also, most of the functionality needed to run the EmTrack merger lies here.
"""

# Imports
import os
from pathlib import Path
import re
import warnings
import pyodbc
import pandas as pd
import datetime
import sqlalchemy as sqla
from openpyxl import load_workbook
import sys
import numpy as np
from otrecodrive.database.AzureSQLServer import AzureSQL


def _quote_ident(name: str) -> str:
    return "[" + str(name).replace("]", "]]") + "]"


def _safe_csv_stem(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(name))
    cleaned = re.sub(r"\.{2,}", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("._ ")
    return cleaned or "export"

# Main class
class AccessToCSV:
    def __init__(self, file_path=''):
        """
        Class used to convert a silo'ed access database to a set of .csv files or to a larger access database.

        :param file_path: Database to be converted
        """
        self.log_file_path = os.path.join(os.getcwd(), 'Logs', str(datetime.datetime.now().date()) + '-log.txt')
        self.logs_directory = os.path.join(os.getcwd(), 'Logs')
        self.file_path = file_path
        self.file_name = os.path.basename(self.file_path).lower()
        self.driver = '{Microsoft Access Driver (*.mdb, *.accdb)}'
        self.table_list = []
        self.csv_directory = os.path.join(os.getcwd(), 'Tables')
        self.excel_ouput_directory = os.path.join(os.getcwd(), 'Non-Added Values')
        self.progress = 0
        
        if not os.path.exists(self.logs_directory):
            os.makedirs(self.logs_directory)
        
        if not os.path.exists(self.csv_directory):
            os.makedirs(self.csv_directory)

        if not os.path.exists(self.excel_ouput_directory):
            os.makedirs(self.excel_ouput_directory)
        
        with open(self.log_file_path, 'a') as log_file:
            log_file.write('\n' + '--------------- New Session ---------------' + '\n')
        
        if file_path != '':
            p = Path(self.file_path)
            if not p.is_file() or p.suffix.lower() not in ('.mdb', '.accdb') or ';' in str(self.file_path):
                raise ValueError(f"Invalid Microsoft Access file path: {self.file_path}")
            try:
                self.connection = pyodbc.connect('DRIVER={};DBQ={};ReadOnly=1'.format(self.driver, self.file_path))
            except Exception as e:
                self.log_err('Initial connection to ' + self.file_path +
                             ' failed. Check database file path and/or permissions: ' + str(e))
                raise

            self.generate_table_list()
        else:
            self.connection = None

    def close(self):
        """Safely close underlying ODBC connection if open."""
        conn = getattr(self, 'connection', None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            self.connection = None
    
    def generate_table_list(self):
        """
        Generates a list of tables in the database.

        :return: None.
        """
        cursor = self.connection.cursor()
        try:
            self.table_list = [row.table_name for row in cursor.tables(tableType='TABLE,VIEW').fetchall()]
        except Exception as e:
            self.log_err('Connection to ' + self.file_path +
                         ' failed when fetching table list. Check database file path and/or permissions: ' + str(e))
            raise
    
    def get_table_list(self):
        """
        Fetches the list of tables.

        :return: A list of tables.
        """
        return self.table_list
    
    def generate_column_list(self, table):
        """
        Generates a list of the columns in a table.

        :param table: Table to get the columns of.
        :return: A list of columns in table.
        """
        try:
            if table not in self.table_list:
                raise ValueError('Chosen table not in database.')
            
            cursor = self.connection.cursor()
            column_list = [row.column_name for row in cursor.columns(table=table)]
            return column_list
        except Exception as e:
            self.log_err('Fatal error occurred getting column names from table ' + table + ' in database ' +
                         self.file_path + ': ' + str(e))
            raise
    
    def dump_table_to_csv(self, table, columns=None):
        """
        Dumps a selected table from the database to a .csv file.

        :param table: Table to be dumped.
        :param columns: Columns to be included.
        :return: None.
        """
        try:
            if table not in self.table_list:
                raise ValueError('Chosen table not in database.')
            
            if columns and not set(columns).issubset(self.generate_column_list(table)):
                raise ValueError('Columns not contained in table.')
        
        except Exception as e:
            self.log_err('Fatal error occurred in dumping table ' + table + ' in database ' + self.file_path +
                         ' : ' + str(e))
            raise
        
        try:
            if not columns:
                query = "SELECT * FROM {0}".format(_quote_ident(table))
            else:
                cols_sql = ", ".join(_quote_ident(c) for c in columns)
                query = "SELECT {0} FROM {1}".format(cols_sql, _quote_ident(table))

            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                df = pd.read_sql(query, self.connection)

            tables_root = Path(os.getcwd(), 'Tables').resolve()
            tables_root.mkdir(parents=True, exist_ok=True)
            safe_name = _safe_csv_stem((self.file_name[:-4] + '_' + table.lower()).replace(' ', '_')) + '.csv'
            out_path = (tables_root / safe_name).resolve()
            if tables_root not in out_path.parents:
                raise ValueError(f"Unsafe CSV output path rejected: {out_path}")
            df.to_csv(out_path, index=False)
        except Exception as e:
            self.log_err('Error occurred in dumping table ' + table + ' in database ' + self.file_path +
                         ' : ' + str(e))
            raise
    
    def log_err(self, err_message):
        """
        Log an error message to the log file.

        :param err_message: Error message to be logged.
        :return: None.
        """
        try:
            with open(self.log_file_path, 'a') as log_file:
                log_file.write(str(datetime.datetime.now().replace(second=0, microsecond=0)) + ' - ' +
                               str(err_message) + '\n')
        except Exception as e:
            print('Error logging encountered an error: ' + str(e))
    
    def dump_database_to_csv(self, tables=None):
        """
        Dump entire database to .csv files.

        :param tables: Tables to be included.
        :return: None.
        """
        try:
            if not tables:
                tables = self.table_list
            
            else:
                if not set(tables).issubset(self.table_list):
                    raise ValueError('Chosen tables are not in database.')
        
        except Exception as e:
            self.log_err('Fatal error occurred in dumping database ' + self.file_path + ' : ' + str(e))
            raise
        
        self.progress = 0
        for index, table in enumerate(tables):
            self.dump_table_to_csv(table)
            self.progress = (index + 1) / max(1, len(tables))

    def dump_all_to_csv(self):
        """Export all Access tables to CSV."""
        return self.dump_database_to_csv(None)

    def dump_selected_to_csv(self, tables):
        """Export selected Access tables to CSV."""
        return self.dump_database_to_csv(tables)

    def add_database_to_local(self, database, tables=None):
        """
        Adds tables to a local sqlite database.
        
        :param database:
        :param tables:
        :return:
        """
        if str(database)[-7:].lower() != '.sqlite':
            raise ValueError("Target database file must end with .sqlite")

        db_url = 'sqlite:///' + str(database)
        database_engine = sqla.create_engine(db_url)
        try:
            self.progress = 0
            target_tables = list(tables) if tables else list(self.table_list)
            total = len(target_tables)
            for i, tbl_name in enumerate(target_tables):
                if tbl_name not in self.table_list:
                    continue
                query = "SELECT * FROM {0}".format(_quote_ident(tbl_name))
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    df = pd.read_sql(query, self.connection)
                df.to_sql(tbl_name, database_engine, if_exists='replace', index=False)
                self.progress = (i + 1) / max(1, total)
        except Exception as e:
            self.log_err('Error occurred in dumping from database ' + self.file_path +
                         ' to local sqlite ' + str(database) + ' : ' + str(e))
            raise
        finally:
            database_engine.dispose()
    
    def add_local_to_azure(self, local):
        """
        Adds the a local database to the azure database.
        
        :param local:
        :return:
        """
        try:
            azure_cred = pd.read_csv('Azure.txt', header=None)
            azure = AzureSQL(azure_cred[0].to_string(index=False), azure_cred[1].to_string(index=False),
                             azure_cred[2].to_string(index=False), azure_cred[3].to_string(index=False))
            azure.setup()
            local_engine = sqla.create_engine('sqlite:///' + local)
            self.progress = 0
            tables = local_engine.table_names()
            total = len(tables)
            for i in range(total):
                try:
                    query = """select * from [{0}]""".format(tables[i])
                    df = pd.read_sql(query, local_engine)
                    azure.add_df_to_table(df, tables[i])
                    self.progress = i / total
                except Exception as e:
                    self.log_err('Error when adding ' + tables[i] + ' to Azure: ' + str(e))
        
        except Exception as e:
            self.log_err('Error in accessing Azure: ' + str(e))
    
    def add_old_em_to_local(self, database):
        """
        Add a the information from the old EmTrack databases to a local database.
        
        :param database:
        :return:
        """
        try:
            if database[-7:] != '.sqlite':
                azure_cred = pd.read_csv('Azure.txt', header=None)
                database_engine = AzureSQL(azure_cred[0].to_string(index=False), azure_cred[1].to_string(index=False),
                                 azure_cred[2].to_string(index=False), azure_cred[3].to_string(index=False)).get_connection()
            else:
                database = 'sqlite:///' + database
                database_engine = sqla.create_engine(database)
        except Exception as e:
            self.log_err('Fatal error occurred in connecting to database ' + database + ' : ' + str(e))
            sys.exit(-1)
        
        try:
            self.add_to_master_tables(database_engine, self.connection)
        except Exception as e:
            self.log_err('Error occurred in dumping from database ' + self.file_path +
                         ' to master tables in database ' + database + ' : ' + str(e))

    @staticmethod
    def get_master_dataframe(source, master_schema, old, new):
        """
        Collects the specified master dataframe for later insertion into Azure. Relies heavily on the master_schema.
        For the EmTrack merge, that schema is located in ActualDBSchema.xlsx.

        :param source: Source database.
        :param master_schema: Spreadsheet containing mappings between the schemas.
        :param old: Old column.
        :param new: Master column.
        :return: Dataframe containing the master table.
        """
        new_cols = [x for x in master_schema[new].values.tolist() if pd.notnull(x)]
        old_cols = [x for x in master_schema['{0} - {1}'.format(new, old)].values.tolist() if pd.notnull(x)]
        cols = {}
        for i in range(len(new_cols)):
            if '!' not in old_cols[i] and '?' not in old_cols[i] and '&' not in old_cols[i]:
                if '#' in old_cols[i]:
                    old_cols[i] = old_cols[i][:-3]
                
                cols.update({old_cols[i]: new_cols[i], })
        
        null_cols = list(set(new_cols) - set(list(cols.values())))
        
        query = """SELECT {0} FROM [{1}]""".format(', '.join(list(cols.keys())), old)
        df = pd.read_sql(query, source)
        df = df.rename(columns=cols)
        # Default values and format adjustments.
        for i in null_cols:
            df[i] = np.nan
        
        return df
    
    def add_to_master_tables(self, database, source):
        """
        Helper function to add to data to the master data, matching new schema. Again, this function heavily relies
        on the contents of ActualDBSchema.xlsx. This is where a majority of the logic that maps old values to
        new values is located.

        :param database:
        :param source:
        :return:
        """

        tables = ['ParentAccount', 'Location', 'Vehicle', 'Tire', 'Inspection', 'Rim', 'VehicleEvents', 'TireEvents']
        self.progress = 0
        master_schema = pd.read_excel('ActualDBSchema.xlsx')
        master_lookup = pd.read_excel('master_lookup.xlsx')

        azure_cred = pd.read_csv('Azure.txt', header=None)
        azure = AzureSQL(azure_cred[0].to_string(index=False), azure_cred[1].to_string(index=False),
                         azure_cred[2].to_string(index=False), azure_cred[3].to_string(index=False))
        azure.setup()

        writer = pd.ExcelWriter(os.path.join(self.excel_ouput_directory, self.file_name[:-3] + 'xlsx'))

        if os.path.isfile(os.path.join(self.excel_ouput_directory, 'master_nonadd.xlsx')):
            master_book = load_workbook(os.path.join(self.excel_ouput_directory, 'master_nonadd.xlsx'))
            master_writer = pd.ExcelWriter(os.path.join(self.excel_ouput_directory, 'master_nonadd.xlsx'), engine = 'openpyxl')
            master_writer.book = master_book
            master_writer.sheets = dict((ws.title, ws) for ws in master_book.worksheets)
        else:
            master_writer = pd.ExcelWriter(os.path.join(self.excel_ouput_directory, 'master_nonadd.xlsx'), engine = 'openpyxl')

        # ParentAccount
        df = self.get_master_dataframe(source, master_schema, 'AcctInfo', 'ParentAccount')
        df['CreatedDate'] = pd.to_datetime(df['CreatedDate'])
        df['CreatedDate'] = df['CreatedDate'].fillna(datetime.datetime.now())
        df['UpdatedDate'] = pd.to_datetime(df['UpdatedDate'])
        df['UpdatedDate'] = df['UpdatedDate'].fillna(datetime.datetime.now())
        strings_to_fix = ['AccountName', 'AccountAddressLine1', 'AccountAddressLine2', 'State', 'City', 'PhoneNumber',
                          'EmailAddress']
        for i in strings_to_fix:
            df[i] = df[i].str.replace('\'', ' ').str.replace('\t', '')

        # Defaults / lookups.
        df['CreatedBy'] = 'CADMIN'
        df['UpdatedBy'] = 'CADMIN'
        df['Shared'] = 1
        df = df[df['AccountName'] != 'Dave\'s Gold Mine']

        # Check for missing values and spit them out!
        df.drop_duplicates(inplace=True)
        req_vals = ['AccountName', 'ZipCode', 'Country', 'EmailAddress']
        filtered_vals = []
        for i in req_vals:
            filtered_vals.append(df[pd.isnull(df[i])])
            df = df[pd.notnull(df[i])]

        df_nonadd = pd.concat(filtered_vals)
        df_nonadd.to_excel(writer, 'ParentAccount')
        df_nonadd.to_excel(master_writer, 'ParentAccount')
        if df.empty:
            df = pd.DataFrame([], columns=df_nonadd.columns.tolist())
        dtyp = {c: sqla.types.VARCHAR(255) for c in df.columns[df.dtypes == 'object'].tolist()}
        df.to_sql('ParentAccount', database, if_exists='append', index=False, dtype=dtyp)
        self.progress = 1 / len(tables)

        # Location
        df = self.get_master_dataframe(source, master_schema, 'AcctInfo', 'Location')
        df['CreatedDate'] = pd.to_datetime(df['CreatedDate'])
        df['CreatedDate'] = df['CreatedDate'].fillna(datetime.datetime.now())
        df['UpdatedDate'] = pd.to_datetime(df['UpdatedDate'])
        df['UpdatedDate'] = df['UpdatedDate'].fillna(datetime.datetime.now())
        strings_to_fix = ['LocationName', 'AddressLine1', 'AddressLine2', 'State', 'City', 'PhoneNumber',
                          'EmailAddress', 'Fax', 'ContactPerson']
        for i in strings_to_fix:
            df[i] = df[i].str.replace('\'', ' ').str.replace('\t', '')

        # Defaults / lookups.
        df['InspectionOrderId'] = 3             # Needs default value, possible lookup. UO ->
        df['ApplicationTypeID'] = 24               # Needs default value, possible lookup. UO ->
        df['Material'] = 40                        # Needs default value, possible lookup. UO ->
        df['SiteSeverityIndex'] = 6                # Needs default value, possible lookup. UO ->
        df['DefaultRemovalTreadDepth'] = 0.000000  # Needs default value, possible lookup. UO ->
        query = "SELECT MarketSegmentId FROM MarketSegment WHERE MarketSegmentName = {0}".format("'Other'")
        df['MarketSegmentId'] = azure.get_connection().execute(query).fetchone()[0]
        query = "SELECT OperationTypeId FROM OperationType WHERE OperationTypetName = {0}".format("'Other'")
        df['OperationTypeId'] = azure.get_connection().execute(query).fetchone()[0]
        df = df.merge(master_lookup[['AverageLoadingReqId#', 'AverageLoadingReqId']].drop_duplicates(),
                      how='left').drop(['AverageLoadingReqId#'], 1)
        df = df.merge(master_lookup[['TreadDepthMethodId#', 'TreadDepthMethodId']].drop_duplicates(),
                      how='left').drop(['TreadDepthMethodId#'], 1)
        df = df.merge(master_lookup[['CuttingId#', 'CuttingId']], how='left').drop(['CuttingId#'], 1)
        df = df[df['LocationName'] != 'Dave\'s Gold Mine']
        df['TreadDepthMethodId'].fillna(1)
        df['ParentAccountId#'] = df['LocationId#']
        df['CreatedBy'] = 'CADMIN'
        df['UpdatedBy'] = 'CADMIN'

        # Check for missing values and spit them out!
        df.drop_duplicates(inplace=True)
        req_vals = ['LocationName', 'AddressLine1', 'AddressLine2', 'Country', 'City', 'ZipCode', 'PhoneNumber',
                    'EmailAddress', 'ContactPerson', 'ParentAccountId#']
        filtered_vals = []
        for i in req_vals:
            filtered_vals.append(df[pd.isnull(df[i])])
            df = df[pd.notnull(df[i])]

        df_nonadd = pd.concat(filtered_vals)
        df_nonadd.to_excel(writer, 'Location')
        df_nonadd.to_excel(master_writer, 'Location')
        if df.empty:
            df = pd.DataFrame([], columns=df_nonadd.columns.tolist())
        dtyp = {c: sqla.types.VARCHAR(255) for c in df.columns[df.dtypes == 'object'].tolist()}
        df.to_sql('Location', database, if_exists='append', index=False, dtype=dtyp)
        self.progress = 2 / len(tables)

        # Generate lookup tables for other tables.
        removal_tread = df[['LocationId#', 'DefaultRemovalTreadDepth']]
        ok_locations = df['LocationId#'].values.tolist()

        # Vehicle
        df = self.get_master_dataframe(source, master_schema, 'AllVeh', 'Vehicle')
        df['CreatedDate'] = datetime.datetime.now()
        df['UpdatedDate'] = df['CreatedDate']

        # Defaults / lookups.
        miles = set(df['CurrentMiles'].values.tolist())
        hours = set(df['CurrentHours'].values.tolist())
        if miles == {0}:
            mileage = 'Hours'
        elif hours == {0}:
            mileage = 'Distance'
        else:
            mileage = 'Both'

        df['MileageType'] = mileage
        query = """SELECT TireSizeId, TireSizeName FROM TireSize WHERE ActiveFlag = 1"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.rename(columns={'TireSizeId#': 'TireSizeName'})
        df = df.merge(azure_lookup, how='left')
        query = """SELECT TireSizeId FROM TireSize WHERE ActiveFlag = 1"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df['TireSizeId'] = df['TireSizeId'].fillna(azure_lookup.iloc[0]['TireSizeId'])
        df = df.merge(master_lookup[['AverageLoadingReqId#', 'AverageLoadingReqId']].drop_duplicates(),
                      how='left')
        # Make/Model/Type
        df = df.merge(master_lookup[['VehicleManufacturerId#', 'ManufacturerId']].drop_duplicates(),
                      how='left').rename(columns={'ManufacturerId': 'ManufacturerId#'})
        df['ManufacturerId#'] = df['ManufacturerId#'].fillna(df['VehicleManufacturerId#'])
        df['ModelId#'] = df['ModelId#'].str.upper()
        df['ManufacturerId#'] = df['ManufacturerId#'].str.upper()
        df['TypeId#'] = df['TypeId#'].str.upper()
        vehicleModelMap = pd.read_csv(os.path.join('LookUpMappers', 'VehicleModel.csv'))
        vehicleModelMap = vehicleModelMap.rename(columns={'Model': 'ModelId#', 'Type': 'TypeId#', 'Manufacturer': 'ManufacturerId#',
                                                          'New Model': 'ModelName', 'New Type': 'TypeName', 'New Manufacturer': 'ManufacturerName'})
        vehicleModelMap['ModelId#'] = vehicleModelMap['ModelId#'].str.upper()
        vehicleModelMap['ManufacturerId#'] = vehicleModelMap['ManufacturerId#'].str.upper()
        vehicleModelMap['TypeId#'] = vehicleModelMap['TypeId#'].str.upper()
        df = df.merge(vehicleModelMap, how='left')
        azure_lookup = pd.read_sql("""select * from [VehicleManufacturer]""", azure.get_connection())[['ManufacturerId', 'ManufacturerName']]
        df = pd.merge(df, azure_lookup, how='left')
        df = df.rename(columns={'ManufacturerId': 'VehicleManufacturerId'})
        azure_lookup = pd.read_sql("""select * from [VehicleModel]""", azure.get_connection())[['ModelId', 'ModelName', 'VehicleTypeID', 'VehicleManufacturerId']]
        df = pd.merge(df, azure_lookup, how='left').rename(columns={'VehicleTypeID': 'TypeId', 'VehicleManufacturerId': 'ManufacturerId'})
        df['ManufacturerId'] = df['ManufacturerId'].apply(lambda x: int(x) if pd.notnull(x) else x)
        df['CreatedBy'] = 'CADMIN'
        df['UpdatedBy'] = 'CADMIN'
        df['ParentAccountId#'] = df['LocationId#']
        df['IsActive'] = 1
        df['VehicleNumber'] = df['VehicleNumber'].fillna(0)
        df = df.merge(removal_tread, how='left')
        df['RemovalTread'] = df['DefaultRemovalTreadDepth']
        df = df.merge(master_lookup[['CuttingId#', 'CuttingId']], how='left').drop(['CuttingId#'], 1)
        df['CurrentMiles'] = round(df['CurrentMiles'] * 1.609344,0)  # Convert miles to km (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['RemovalTread'] = round(df['RemovalTread'] / 32 * 25.4,0) # Convert tread depth 32nds to mm (EMTrack III exports in imperial, EMTrack IV imports in metric)

        # Check for missing values and spit them out!
        df.drop_duplicates(inplace=True)
        req_vals = ['VehicleNumber', 'ManufacturerId', 'TypeId', 'ModelId', 'TireSizeId', 'ParentAccountId#',
                    'LocationId#']
        filtered_vals = []
        for i in req_vals:
            filtered_vals.append(df[pd.isnull(df[i])])
            df = df[pd.notnull(df[i])]

        filtered_vals.append(df[df['LocationId#'].apply(lambda x: True if x not in ok_locations else False)])
        df = df[df['LocationId#'].apply(lambda x: True if x in ok_locations else False)]
        df_nonadd = pd.concat(filtered_vals)
        df_nonadd = df_nonadd.drop(['ModelName', 'ManufacturerName', 'TypeName'], axis=1)
        df_nonadd.to_excel(writer, 'Vehicle')
        df_nonadd.to_excel(master_writer, 'Vehicle')
        if df.empty:
            df = pd.DataFrame([], columns=df_nonadd.columns.tolist())
        else:
            df = df.drop(['TireSizeName', 'AverageLoadingReqId#', 'VehicleManufacturerId#', 'TypeName',
                          'ModelId#', 'TypeId#', 'ManufacturerId#', 'ManufacturerName', 'ModelName',
                          'DefaultRemovalTreadDepth'], axis=1)

        dtyp = {c: sqla.types.VARCHAR(255) for c in df.columns[df.dtypes == 'object'].tolist()}
        df.to_sql('Vehicle', database, if_exists='append', index=False, dtype=dtyp)
        self.progress = 3 / len(tables)

        ok_vehicles = df['VehicleId#'].values.tolist()

        # TODO: Fix temps (Tire)
        # Tire
        df = self.get_master_dataframe(source, master_schema, 'AllTire', 'Tire')
        df['CreatedDate'] = pd.to_datetime(df['CreatedDate'])
        df['CreatedDate'] = df['CreatedDate'].fillna(datetime.datetime.now())
        df['UpdatedDate'] = pd.to_datetime(df['UpdatedDate'])
        df['UpdatedDate'] = df['UpdatedDate'].fillna(datetime.datetime.now())

        # Temps
        df['FillTypeId'] = np.nan              # Lookup.

        # Defaults / lookups.
        tire_lookup = pd.read_csv(os.path.join('LookUpMappers', 'TireSize.csv')).rename(columns={'Size': 'SizeId#', 'Manufacturer': 'ManufacturerId#', 'New Size': 'TireSizeName', 'New Manufacturer': 'ManufacturerName'})
        df['ManufacturerId#'] = df['ManufacturerId#'].str.upper()
        df['SizeId#'] = df['SizeId#'].str.upper()
        df = df.merge(tire_lookup, how='left')
        query = """SELECT ManufacturerId, ManufacturerName FROM TireManufacturer WHERE ActiveFlag = 1"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(azure_lookup, how='left')
        query = """SELECT TireManufacturerId, TireSizeName, TireSizeId FROM TireSize WHERE ActiveFlag = 1"""
        azure_lookup = pd.read_sql(query, azure.get_connection()).rename(columns={'TireManufacturerId': 'ManufacturerId'})
        df = df.merge(azure_lookup, how='left').rename(columns={'TireSizeId': 'SizeId'})
        type_lookup = pd.read_csv(os.path.join('LookUpMappers', 'TireType.csv')).rename(columns={'Value': 'TypeId#', 'Map': 'TypeName'})
        df['TypeId#'] = df['TypeId#'].str.upper()
        query = """SELECT TireManufacturerId, TypeName, TypeId FROM TireType WHERE ActiveFlag = 1"""
        azure_lookup = pd.read_sql(query, azure.get_connection()).rename(columns={'TireManufacturerId': 'ManufacturerId'})
        df = df.merge(type_lookup, how='left')
        df = df.merge(azure_lookup, how='left')

        df = df.merge(master_lookup[['TireDispositionId#', 'DispositionId']], how='left')
        df['DispositionId'] = df['DispositionId'].fillna(8)
        df['StarRatingId#'] = df['PlyId#']
        df = df.merge(master_lookup[['StarRatingId#', 'StarRatingId']].drop_duplicates(),
                      how='left')
        ply_lookup = pd.read_csv(os.path.join('LookUpMappers', 'Plycode.csv')).rename(columns={'Value': 'PlyId#', 'Map': 'RatingName'})
        query = """SELECT * FROM TirePlyRating"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(ply_lookup, how='left')
        df['RatingName'] = df['RatingName'].apply(lambda x: str(int(x)) if pd.notnull(x) else x)
        df = df.merge(azure_lookup, how='left').rename(columns={'RatingId': 'PlyId'})
        ind_lookup = pd.read_csv(os.path.join('LookUpMappers', 'TireIndCode.csv')).rename(columns={'Value': 'IndCodeId#', 'Map': 'CodeName'})
        query = """SELECT * FROM TireIndCode"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(ind_lookup, how='left')
        df['CodeName'] = df['CodeName'].apply(lambda x: str(x) if pd.notnull(x) else x)
        df = df.merge(azure_lookup, how='left').rename(columns={'CodeId': 'IndCodeId'})
        compound_lookup = pd.read_csv(os.path.join('LookUpMappers', 'Compound.csv')).rename(columns={'Value': 'CompoundId#', 'Map': 'CompoundName'})
        query = """SELECT CompoundId, CompoundName FROM TireCompound"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(compound_lookup, how='left')
        df['CompoundName'] = df['CompoundName'].apply(lambda x: str(x) if pd.notnull(x) else x)
        df = df.merge(azure_lookup, how='left')
        df['MileageType'] = mileage
        df['CreatedBy'] = 'CADMIN'
        df['UpdatedBy'] = 'CADMIN'
        df['RegisteredDate'] = df['CreatedDate']
        df['IsMountToRim'] = 0
        df['ParentAccountId#'] = df['LocationId#']
        df['VehicleId#'] = df['VehicleId#'].fillna(np.nan)
        df['VehicleId#'] = df['VehicleId#'].apply(lambda x: np.nan if x == 0 else x)
        df['IsActive'] = 1
        df['ManufacturerId'] = df['ManufacturerId'].apply(lambda x: int(x) if (pd.notnull(x) and np.isfinite(x)) else x)
        df['TireStatusId'] = df['DispositionId'].copy()
        # Ensure that Status is retread if disposition is retread, otherwise new.
        df['TireStatusId'] = df['TireStatusId'].apply(lambda x: 5 if x == 3 else 7)
        df['CurrentMiles'] = round(df['CurrentMiles']*1.609344,0)              # Convert miles to km (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['OriginalTread'] = round(df['OriginalTread'] / 32 * 25.4,0)         # Convert tread depth 32nds to mm (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['PurchasedTread'] = round(df['PurchasedTread'] / 32 * 25.4,0)       # Convert tread depth 32nds to mm (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['RemoveAt'] = round(df['RemoveAt'] / 32 * 25.4,0)                   # Convert tread depth 32nds to mm (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['OutsideTread'] = round(df['OutsideTread'] / 32 * 25.4,0)           # Convert tread depth 32nds to mm (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['InsideTread'] = round(df['InsideTread'] / 32 * 25.4,0)             # Convert tread depth 32nds to mm (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['CurrentTreadDepth'] = round(df['CurrentTreadDepth'] / 32 * 25.4,0) # Convert tread depth 32nds to mm (EMTrack III exports in imperial, EMTrack IV imports in metric)

        df['PurchaseCost'] = df['PurchaseCost'].fillna(0)
        df['RepairCost'] = df['RepairCost'].fillna(0)
        df['RetreadCost'] = df['RetreadCost'].fillna(0)
        df['CostAdjustment'] = df['CostAdjustment'].fillna(0)
        df['NetCost'] = df['NetCost'].fillna(0)
        df['SoldAmount'] = df['SoldAmount'].fillna(0)
        df['FillCost'] = df['FillCost'].fillna(0)
        df['CasingValue'] = df['CasingValue'].fillna(0)
        df['RetreadCount'] = df['RetreadCount'].fillna(0)
        df['RepairCount'] = df['RepairCount'].fillna(0)
        df['TotalRetreadCost'] = df['RetreadCost']
        df['TotalRepairCost'] = df['RepairCost']
        df['TotalCasingValue'] = df['CasingValue']

        df1 = df[((df['DispositionId'] == 8) | (df['DispositionId'] == 7)) & (df['RetreadCount'] == 0)].copy()
        df1['ActualNetCost'] = (df1['PurchaseCost'] + df1['FillCost'] + df1['RepairCost']) - (df1['CasingValue'] + df1['SoldAmount'])
        df2 = df[((df['DispositionId'] == 8) | (df['DispositionId'] == 7)) & (df['RetreadCount'] > 0)].copy()
        df2['ActualNetCost'] = (df2['RetreadCost'] + df2['FillCost'] + df2['RepairCost']) - (df2['CasingValue'] + df2['SoldAmount'])
        df3 = df[((df['DispositionId'] != 8) & (df['DispositionId'] != 7))].copy()
        df3['ActualNetCost'] = (df3['PurchaseCost'] + df3['RetreadCost'] + (df3['FillCost'] * (df3['RetreadCount'] + 1)) + df3['RepairCost']) - (df3['CasingValue'] + df3['SoldAmount'] + df3['CostAdjustment'])
        df4 = pd.concat([df1,df2,df3])
        df = df.merge(df4, how='left')

        # Check for missing values and spit them out!
        df.drop_duplicates(inplace=True)
        req_vals = ['TireSerialNo', 'RegisteredDate', 'MileageType', 'DispositionId', 'IsMountToRim', 'ManufacturerId',
                    'TypeId', 'SizeId']
        filtered_vals = []
        for i in req_vals:
            filtered_vals.append(df[pd.isnull(df[i])])
            df = df[pd.notnull(df[i])]

        filtered_vals.append(df[df['LocationId#'].apply(lambda x: True if x not in ok_locations else False)])
        df = df[df['LocationId#'].apply(lambda x: True if x in ok_locations else False)]
        df_nonadd = pd.concat(filtered_vals)
        df_nonadd = df_nonadd.drop(['ManufacturerName', 'TypeName'], axis=1)
        df_nonadd.to_excel(writer, 'Tire')
        df_nonadd.to_excel(master_writer, 'Tire')
        if df.empty:
            df = pd.DataFrame([], columns=df_nonadd.columns.tolist())
        else:
            df = df.drop(['CompoundId#', 'CompoundName', 'PlyId#', 'RatingName', 'StarRatingId#', 'ManufacturerName',
                          'TireSizeName', 'SizeId#', 'ManufacturerId#', 'TypeId#', 'TypeName', 'TireDispositionId#',
                          'IndCodeId#', 'CodeName'], axis=1)

        dtyp = {c: sqla.types.VARCHAR(255) for c in df.columns[df.dtypes == 'object'].tolist()}
        df.to_sql('Tire', database, if_exists='append', index=False, dtype=dtyp)
        self.progress = 4 / len(tables)

        ok_tires = df['TireId#'].values.tolist()

        # Rim
        df = self.get_master_dataframe(source, master_schema, 'AllRim', 'Rim')
        df['CreatedDate'] = pd.to_datetime(df['CreatedDate'])
        df['CreatedDate'] = df['CreatedDate'].fillna(datetime.datetime.now())
        df['UpdatedDate'] = pd.to_datetime(df['UpdatedDate'])
        df['UpdatedDate'] = df['UpdatedDate'].fillna(datetime.datetime.now())

        # Defaults / lookups.
        df['SizeId#'] = df['SizeId#'].str.upper()
        df['ManufacturerId#'] = df['ManufacturerId#'].str.upper()
        df['TypeId#'] = df['TypeId#'].str.upper()
        rim_man_lookup = pd.read_csv(os.path.join('LookUpMappers', 'RimManufacturer.csv')).rename(columns={'Value': 'ManufacturerId#', 'Map': 'ManufacturerName'})
        query = """SELECT ManufacturerId, ManufacturerName FROM RimManufacturer"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(rim_man_lookup, how='left')
        df = df.merge(azure_lookup, how='left')
        rim_size_lookup = pd.read_csv(os.path.join('LookUpMappers', 'RimSize.csv')).rename(columns={'Value': 'SizeId#', 'Map': 'SizeName'})
        query = """SELECT SizeId, SizeName FROM RimSize"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(rim_size_lookup, how='left')
        df = df.merge(azure_lookup, how='left')
        rim_type_lookup = pd.read_csv(os.path.join('LookUpMappers', 'RimType.csv')).rename(columns={'Value': 'TypeId#', 'Map': 'TypeName'})
        query = """SELECT TypeId, TypeName, ManufacturerId FROM RimType"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(rim_type_lookup, how='left')
        df = df.merge(azure_lookup, how='left')
        query = """SELECT DispositionId, DispositionName FROM RimDisposition"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(azure_lookup, how='left')
        df['DispositionId'] = df['DispositionId'].fillna(1)
        df['MileageType'] = mileage
        df['CreatedBy'] = 'CADMIN'
        df['UpdatedBy'] = 'CADMIN'
        df['InspectionIntervalMiles'] = 0
        df['IsMountToTire'] = 0
        df['RegistrationDate'] = df['CreatedDate']
        df['ParentAccountId#'] = df['LocationId#']
        df['VehicleId#'] = df['VehicleId#'].fillna(np.nan)
        df['VehicleId#'] = df['VehicleId#'].apply(lambda x: np.nan if x == 0 else x)
        df['TireId#'] = df['TireId#'].fillna(np.nan)
        df['IsActive'] = 1
        df['ManufacturerId'] = df['ManufacturerId'].apply(lambda x: int(x) if (pd.notnull(x) and np.isfinite(x)) else x)
        df['CurrentMiles'] = round(df['CurrentMiles'] * 1.609344,0)  # Convert miles to km (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['InspectionIntervalMiles'] = round(df['InspectionIntervalMiles'] * 1.609344,0)  # Convert miles to km (EMTrack III exports in imperial, EMTrack IV imports in metric)

        # Check for missing values and spit them out!
        df.drop_duplicates(inplace=True)
        req_vals = ['RimSerialNo', 'RegistrationDate', 'ManufacturerId', 'SizeId', 'TypeId', 'DispositionId']
        filtered_vals = []
        for i in req_vals:
            filtered_vals.append(df[pd.isnull(df[i])])
            df = df[pd.notnull(df[i])]

        filtered_vals.append(df[df['LocationId#'].apply(lambda x: True if x not in ok_locations else False)])
        df = df[df['LocationId#'].apply(lambda x: True if x in ok_locations else False)]
        df_nonadd = pd.concat(filtered_vals)
        df_nonadd = df_nonadd.drop(['ManufacturerName', 'TypeName', 'SizeName'], axis=1)
        df_nonadd.to_excel(writer, 'Rim')
        df_nonadd.to_excel(master_writer, 'Rim')
        if df.empty:
            df = pd.DataFrame([], columns=df_nonadd.columns.tolist())
        else:
            df = df.drop(['ManufacturerId#', 'ManufacturerName', 'SizeId#', 'SizeName', 'TypeId#', 'TypeName',
                          'DispositionName'], axis=1)

        dtyp = {c: sqla.types.VARCHAR(255) for c in df.columns[df.dtypes == 'object'].tolist()}
        df.to_sql('Rim', database, if_exists='append', index=False, dtype=dtyp)
        self.progress = 5 / len(tables)

        ok_rims = df['RimId#'].values.tolist()

        # Inspection
        df = self.get_master_dataframe(source, master_schema, 'AllHistory', 'Inspection')
        df['CreatedDate'] = datetime.datetime.now()
        df['UpdatedDate'] = df['CreatedDate']
        strings_to_fix = ['Comments', 'Action']
        for i in strings_to_fix:
            df[i] = df[i].str.replace('\'', ' ').str.replace('\t', '')

        # Defaults / lookups.
        query = """SELECT WearCondID, WearCond FROM WEARCOND"""
        access_lookup = pd.read_sql(query, source)
        df = df.merge(access_lookup, how='left')
        wear_cond_lookup = pd.read_csv(os.path.join('LookUpMappers', 'InspectionWearCond.csv')).rename(columns={'Value': 'WearCond', 'Map': 'WearConditionName'})
        query = """SELECT WearConditionId, WearConditionName FROM TireWearCondition"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(wear_cond_lookup, how='left')
        df = df.merge(azure_lookup, how='left')
        query = """SELECT CondID, CasingCond FROM CasingCond"""
        access_lookup = pd.read_sql(query, source)
        df = df.merge(access_lookup, how='left')
        casing_cond_lookup = pd.read_csv(os.path.join('LookUpMappers', 'InspectionCasingCond.csv')).rename(columns={'Value': 'CasingCond', 'Map': 'CasingConditionName'})
        query = """SELECT CasingConditionId, CasingConditionName FROM TireCasingCondition"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(casing_cond_lookup, how='left')
        df = df.merge(azure_lookup, how='left')
        query = """SELECT RmvCodeID, RmvCode FROM RMVCODE"""
        access_lookup = pd.read_sql(query, source)
        df = df.merge(access_lookup, how='left')
        df['RmvCode'] = df['RmvCode'].str.upper()
        rmv_lookup = pd.read_csv(os.path.join('LookUpMappers', 'RemovalReason.csv')).rename(columns={'Value': 'RmvCode', 'Map': 'ReasonName'})
        df = df.merge(rmv_lookup, how='left')
        df['ReasonName'] = np.where(pd.isnull(df['RmvCode']), 'None', df['ReasonName'])
        df['ReasonName'] = df['ReasonName'].fillna('Unknown/Unclear')
        df['ReasonName'] = df['ReasonName'].apply(lambda x: np.nan if x == 'None' else x)
        query = """SELECT ReasonId, ReasonName FROM TireRemovalReason WHERE ActiveFlag = 1"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(azure_lookup, how='left')
        df = df.rename(columns={'ReasonId': 'RemovalReasonId'})
        query = """SELECT DispositionId, DispositionName FROM TireDisposition"""
        azure_lookup = pd.read_sql(query, azure.get_connection())
        df = df.merge(azure_lookup, how='left')
        df['DispositionId'] = df['DispositionId'].fillna(8)
        #df['NewHours'] = df['Hrs_End'] - df['Hrs_Beg']
        #df['NewMiles'] = df['Mi_End'] - df['Mi_Beg']
        #df['NewHours'] = df['Hrs_End']
        #df['NewMiles'] = df['Mi_End']
        df['CreatedBy'] = 'CADMIN'
        df['UpdatedBy'] = 'CADMIN'
        df['ParentAccountId#'] = df['LocationId#']
        df['TireId#'] = df['TireId#'].fillna(np.nan)
        df['RimId#'] = df['RimId#'].fillna(np.nan)
        df = df.loc[pd.notnull(df['VehicleId#'])]
        df = df.loc[df['VehicleId#'] != 0]
        df['OutsideTread'] = round(df['OutsideTread'] / 32 * 25.4,0)           # Convert tread depth 32nds to mm (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['InsideTread'] = round(df['InsideTread'] / 32 * 25.4,0)             # Convert tread depth 32nds to mm (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['CurrentTreadDepth'] = round(df['CurrentTreadDepth'] / 32 * 25.4,0) # Convert tread depth 32nds to mm (EMTrack III exports in imperial, EMTrack IV imports in metric)
        df['NewMiles'] = round(df['NewMiles'] * 1.609344,0)  # Convert miles to km (EMTrack III exports in imperial, EMTrack IV imports in metric)

        # Check for missing values and spit them out!
        df.drop_duplicates(inplace=True)
        req_vals = ['InspectionDate', 'Action', 'VehicleId#']
        filtered_vals = []
        for i in req_vals:
            filtered_vals.append(df[pd.isnull(df[i])])
            df = df[pd.notnull(df[i])]

        filtered_vals.append(df[df['LocationId#'].apply(lambda x: True if x not in ok_locations else False)])
        df = df[df['LocationId#'].apply(lambda x: True if x in ok_locations else False)]
        filtered_vals.append(df[df['VehicleId#'].apply(lambda x: True if (x not in ok_vehicles) else False)])
        df = df[df['VehicleId#'].apply(lambda x: True if x in ok_vehicles else False)]
        df_nonadd = pd.concat(filtered_vals)
        df_nonadd = df_nonadd.drop(['WearConditionName', 'CasingConditionName', 'ReasonName'], axis=1)
        df_nonadd.to_excel(writer, 'Inspection')
        df_nonadd.to_excel(master_writer, 'Inspection')
        if df.empty:
            df = pd.DataFrame([], columns=df_nonadd.columns.tolist())
        else:
            df = df.drop(['RmvCodeID', 'RmvCode', 'ReasonName', 'DispositionName', 'WearCondID', 'WearCond',
                          'WearConditionName', 'CondID', 'CasingCond', 'CasingConditionName', 'Hrs_Beg', 'Mi_Beg'], axis=1)

        dtyp = {c: sqla.types.VARCHAR(255) for c in df.columns[df.dtypes == 'object'].tolist()}
        df.to_sql('Inspection', database, if_exists='append', index=False, dtype=dtyp)
        self.progress = 6 / len(tables)


        # ---------------------------------------------------------------------------
        # Vehicle Events

        df = self.get_master_dataframe(source, master_schema, 'VehHours', 'VehicleEvents')
        df = df.merge(master_lookup[['VehEventName#', 'VehEventName']].drop_duplicates(),how='left')
        df.rename(columns={'VehEventName#': 'EventName#', 'VehEventName': 'EventName'}, inplace=True)

        df = df[(df['EventDate'] > datetime.date(year=1980, month=1, day=1))]

        query = """SELECT VehID, VehUserID FROM VEHICLES"""
        access_lookup = pd.read_sql(query, source).rename(columns={'VehID': 'VehicleId#', 'VehUserID': 'VehicleName'})
        df = df.merge(access_lookup, how='left')
        df['User'] = 'CADMIN'
        df['Miles'] = round(df['Miles'] * 1.609344, 0)  # Convert miles to km
        df.drop_duplicates(inplace=True)

        req_vals = ['EventDate', 'EventName', 'VehicleId#']
        filtered_vals = []
        for i in req_vals:
            filtered_vals.append(df[pd.isnull(df[i])])
            df = df[pd.notnull(df[i])]

        filtered_vals.append(df[df['VehicleId#'].apply(lambda x: True if (x not in ok_vehicles) else False)])
        df = df[df['VehicleId#'].apply(lambda x: True if x in ok_vehicles else False)]
        df_nonadd = pd.concat(filtered_vals)
        df_nonadd.to_excel(writer, 'VehicleEvents')
        df_nonadd.to_excel(master_writer, 'VehicleEvents')

        if df.empty:
            df = pd.DataFrame([], columns=df_nonadd.columns.tolist())
        else:
            df = df.drop(['EventName#','VehicleName'], axis=1)

        dtyp = {c: sqla.types.VARCHAR(255) for c in df.columns[df.dtypes == 'object'].tolist()}
        df.to_sql('VehicleEvents', database, if_exists='append', index=False, dtype=dtyp)
        self.progress = 7 / len(tables)

        # ---------------------------------------------------------------------------
        # Tire Events
        df = self.get_master_dataframe(source, master_schema, 'AllHistory', 'Inspection')
        df.rename(columns={'InspectionId': 'EventId#', 'Action': 'TireEventName#', 'InspectionDate': 'EventDate', 'DispositionName': 'TireDispositionName#', 'CurrentTreadDepth': 'TreadDepth',
                           'CurrentPressure': 'Pressure', 'NewHours': 'Hours', 'NewMiles': 'Km'}, inplace=True)
        df['TreadDepth'] = round(df['TreadDepth'] / 32 * 25.4, 0) # Convert tread depth 32nds to mm
        df = df[(df['EventDate'] > datetime.date(year=1980,month=1,day=1))]

        df = df.merge(master_lookup[['TireEventName#', 'TireEventName']].drop_duplicates(),how='left')
        df.rename(columns={'TireEventName#': 'EventName#', 'TireEventName': 'EventName'}, inplace=True)
        df = df.merge(master_lookup[['TireDispositionName#', 'TireDispositionName']].drop_duplicates(), how='left')
        df.rename(columns={'TireDispositionName#': 'Disposition#', 'TireDispositionName': 'Disposition'}, inplace=True)
        query = """SELECT VehID, VehUserID FROM VEHICLES"""
        access_lookup = pd.read_sql(query, source).rename(columns={'VehID': 'VehicleId#', 'VehUserID': 'VehicleNumber'})
        df = df.merge(access_lookup, how='left')
        td_lookup = master_lookup[['TireDispositionId#', 'DispositionId']].drop_duplicates().rename(columns={'TireDispositionId#': 'Disposition#'})
        df = df.merge(td_lookup, how='left')
        query = """SELECT * FROM Tires"""
        access_lookup = pd.read_sql(query, source).rename(columns={'TireID': 'TireId#'})
        access_lookup = access_lookup.drop(['AcctID','SerialNo','TManID','TypeID','TSizeID','Test','Lot','IndCode','Disposition','VehID','WheelPos','InvType','NS_New','NS_Current','NS_Remove',
                                            'PercentWorn','Notes','CreateDt','CreateID','ModDt','ModID','Owner','Hrs_Proj','Hrs_Tot','Hrs_Current','Dist_Proj','Dist_Current','Dist_Total',
                                            'WearCondID','Pres_Temp','Adjust_Pend','Adjust_Group','Adjust_DT','relocate','IndexPos','BarCode','LastVehID','PONumber','Sold','SoldTo','SoldToLoc',
                                            'Ply','UsedTire','LastWheel','CasingID','LastCasing','NS_Purchase','NS_Current2','NS_Current3','BrandNo','Flipped','PendWarr','FType','Pres_Current',
                                            'Pres_Recommend','CompCust','RetreadTire'], axis=1)
        df = df.merge(access_lookup, how='left')

        df['Cost_New'] = df['Cost_New'].fillna(0)
        df['Cost_Repair'] = df['Cost_Repair'].fillna(0)
        df['Cost_Retread'] = df['Cost_Retread'].fillna(0)
        df['Cost_Adjust'] = df['Cost_Adjust'].fillna(0)
        df['Cost_Total'] = df['Cost_Total'].fillna(0)
        df['Cost_Sold'] = df['Cost_Sold'].fillna(0)
        df['Cost_Foam'] = df['Cost_Foam'].fillna(0)
        df['CasingValue'] = df['CasingValue'].fillna(0)
        df['No_Retreads'] = df['No_Retreads'].fillna(0)
        df['No_Repairs'] = df['No_Repairs'].fillna(0)

        df1 = df[((df['DispositionId'] == 8) | (df['DispositionId'] == 7)) & (df['No_Retreads'] == 0)].copy()
        df1['Cost'] = (df1['Cost_New'] + df1['Cost_Foam'] + df1['Cost_Repair']) - (df1['CasingValue'] + df1['Cost_Sold'])
        df2 = df[((df['DispositionId'] == 8) | (df['DispositionId'] == 7)) & (df['No_Retreads'] > 0)].copy()
        df2['Cost'] = (df2['Cost_Retread'] + df2['Cost_Foam'] + df2['Cost_Repair']) - (df2['CasingValue'] + df2['Cost_Sold'])
        df3 = df[((df['DispositionId'] != 8) & (df['DispositionId'] != 7))].copy()
        df3['Cost'] = (df3['Cost_New'] + df3['Cost_Retread'] + (df3['Cost_Foam'] * (df3['No_Retreads'] + 1)) + df3['Cost_Repair']) - (df3['CasingValue'] + df3['Cost_Sold'] + df3['Cost_Adjust'])
        df4 = pd.concat([df1,df2,df3])
        df = df.merge(df4, how='left')

        df['Km'] = round(df['Km'] * 1.609344, 0)  # Convert miles to km
        df['User'] = 'CADMIN'

        df.drop_duplicates(inplace=True)

        req_vals = ['EventDate', 'EventName', 'Disposition', 'TireId#', 'VehicleId#']
        filtered_vals = []
        for i in req_vals:
            filtered_vals.append(df[pd.isnull(df[i])])
            df = df[pd.notnull(df[i])]

        filtered_vals.append(df[df['VehicleId#'].apply(lambda x: True if (x not in ok_vehicles) else False)])
        df = df[df['VehicleId#'].apply(lambda x: True if x in ok_vehicles else False)]
        filtered_vals.append(df[df['TireId#'].apply(lambda x: True if (x not in ok_tires) else False)])
        df = df[df['TireId#'].apply(lambda x: True if x in ok_tires else False)]
        df_nonadd = pd.concat(filtered_vals)
        df_nonadd.to_excel(writer, 'TireEvents')
        df_nonadd.to_excel(master_writer, 'TireEvents')

        if df.empty:
            df = pd.DataFrame([], columns=df_nonadd.columns.tolist())
        else:
            df = df.drop(['EventName#','Disposition#','LocationId#','ParentAccountId#','EventName#','TireSerialNumber','BrandNumber','OutsideTread','InsideTread',
                          'CondID','CondID','WearCondID','RmvCodeID','Disposition#','RimId#','RimDispositionId','CreatedBy','ImagesLocation',
                          'MiddleTread','PressureUnitId','UpdatedBy','UpdatedDate','CreatedDate','VehicleId#','DispositionId','No_Retreads','No_Repairs','Cost_New',
                          'Cost_Repair','Cost_Retread','Cost_Adjust','Cost_Total','Cost_Sold','Cost_Foam','CasingValue','Hrs_Beg','Mi_Beg'], axis=1)

        dtyp = {c: sqla.types.VARCHAR(255) for c in df.columns[df.dtypes == 'object'].tolist()}
        df.to_sql('TireEvents', database, if_exists='append', index=False, dtype=dtyp)
        self.progress = 8 / len(tables)


        tables = database.table_names()
        writer.save()
        master_writer.save()


        # Drop duplicate from master tables
        for index, table in enumerate(tables):
            query = """select * from [{0}]""".format(table)
            df = pd.read_sql(query, database)
            df.drop_duplicates(inplace=True)
            df.to_sql(table, database, if_exists='replace', dtype=dtyp, index=False)



    def old_em_to_new_azure(self, local):
        """
        This function takes an individual database and adds it to Azure for the EmTrack merge. Errors are logged.

        :param local:
        :return:
        """

        try:
            azure_cred = pd.read_csv('Azure.txt', header=None)
            azure = AzureSQL(azure_cred[0].to_string(index=False), azure_cred[1].to_string(index=False),
                             azure_cred[2].to_string(index=False), azure_cred[3].to_string(index=False))
            azure.setup()
            local_engine = sqla.create_engine('sqlite:///' + local)
            self.progress = 0
            tables = local_engine.table_names()
            total = len(tables)

            # Parent Account
            try:
                query = """select * from [ParentAccount]"""
                df = pd.read_sql(query, local_engine)
                if not df.empty:
                    df['CreatedDate'] = df['CreatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df['UpdatedDate'] = df['UpdatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df.drop_duplicates(subset=['ParentAccountId#'], inplace=True)
                    try:
                        azure.data_engine.execute("""ALTER TABLE ParentAccount ADD ParentAccountId# INT NULL""")
                    except Exception as e:
                        print(e)

                    azure.add_df_to_table(df, 'ParentAccount')

                self.progress = 1 / total
            except Exception as e:
                self.log_err('Error when adding ' + 'Location' + ' to Azure: ' + str(e))
                print('Error')
            
            parent_account_lookup = azure.get_dataframe_from_sql('ParentAccount',
                                                                 ['ParentAccountId', 'ParentAccountId#'])
            parent_account_lookup = parent_account_lookup.dropna(how='any')
            azure.data_engine.execute("""ALTER TABLE ParentAccount DROP COLUMN ParentAccountId#""")
            
            # Location
            try:
                query = """select * from [Location]"""
                df = pd.read_sql(query, local_engine)
                if not df.empty:
                    df['CreatedDate'] = df['CreatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df['UpdatedDate'] = df['UpdatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df = pd.merge(df, parent_account_lookup, how='left').drop(['ParentAccountId#'], 1)
                    df.drop_duplicates(subset=['LocationId#'], inplace=True)
                    try:
                        azure.data_engine.execute("""ALTER TABLE Location ADD LocationId# INT NULL""")
                    except Exception as e:
                        print(e)

                    azure.add_df_to_table(df, 'Location')

                self.progress = 2 / total
            except Exception as e:
                self.log_err('Error when adding ' + 'Location' + ' to Azure: ' + str(e))
                print('Error')
            
            location_lookup = azure.get_dataframe_from_sql('Location', ['LocationId', 'LocationId#'])
            location_lookup = location_lookup.dropna(how='any')
            azure.data_engine.execute("""ALTER TABLE Location DROP COLUMN LocationId#""")
            
            # Vehicle
            try:
                query = """select * from [Vehicle]"""
                df = pd.read_sql(query, local_engine)
                if not df.empty:
                    df['CreatedDate'] = df['CreatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df['UpdatedDate'] = df['UpdatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df = pd.merge(df, parent_account_lookup, how='left').drop(['ParentAccountId#'], 1)
                    df = pd.merge(df, location_lookup, how='left').drop(['LocationId#'], 1)
                    df.drop_duplicates(subset=['VehicleId#'], inplace=True)
                    try:
                        azure.data_engine.execute("""ALTER TABLE Vehicle ADD VehicleId# INT NULL""")
                    except Exception as e:
                        print(e)

                    azure.add_df_to_table(df, 'Vehicle')

                self.progress = 3 / total
            except Exception as e:
                self.log_err('Error when adding ' + 'Vehicle' + ' to Azure: ' + str(e))
                print('Error')
            
            vehicle_lookup = azure.get_dataframe_from_sql('Vehicle', ['VehicleId', 'VehicleId#'])
            vehicle_lookup = vehicle_lookup.dropna(how='any')
            azure.data_engine.execute("""ALTER TABLE Vehicle DROP COLUMN VehicleId#""")
            
            # Tire
            try:
                query = """select * from [Tire]"""
                df = pd.read_sql(query, local_engine)
                if not df.empty:
                    df['CreatedDate'] = df['CreatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df['UpdatedDate'] = df['UpdatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df = pd.merge(df, parent_account_lookup, how='left').drop(['ParentAccountId#'], 1)
                    df = pd.merge(df, location_lookup, how='left').drop(['LocationId#'], 1)
                    df = pd.merge(df, vehicle_lookup, how='left').drop(['VehicleId#'], 1)
                    df.drop_duplicates(subset=['TireId#'], inplace=True)
                    try:
                        azure.data_engine.execute("""ALTER TABLE Tire ADD TireId# INT NULL""")
                    except Exception as e:
                        print(e)

                    azure.add_df_to_table(df, 'Tire')

                self.progress = 4 / total
            except Exception as e:
                self.log_err('Error when adding ' + 'Tire' + ' to Azure: ' + str(e))
                print('Error')
            
            tire_lookup = azure.get_dataframe_from_sql('Tire', ['TireId', 'TireId#'])
            tire_lookup = tire_lookup.dropna(how='any')
            azure.data_engine.execute("""ALTER TABLE Tire DROP COLUMN TireId#""")
            
            # Rim
            rims_added = False
            try:
                query = """select * from [Rim]"""
                df = pd.read_sql(query, local_engine)
                if not df.empty:
                    rims_added = True
                    df['CreatedDate'] = df['CreatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df['UpdatedDate'] = df['UpdatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df = pd.merge(df, parent_account_lookup, how='left').drop(['ParentAccountId#'], 1)
                    df = pd.merge(df, location_lookup, how='left').drop(['LocationId#'], 1)
                    df = pd.merge(df, vehicle_lookup, how='left').drop(['VehicleId#'], 1)
                    df = pd.merge(df, tire_lookup, how='left').drop(['TireId#'], 1)
                    df.drop_duplicates(subset=['RimId#'], inplace=True)
                    try:
                        azure.data_engine.execute("""ALTER TABLE Rim ADD RimId# INT NULL""")
                    except Exception as e:
                        print(e)
                
                    azure.add_df_to_table(df, 'Rim')

                self.progress = 5 / total
            except Exception as e:
                self.log_err('Error when adding ' + 'Rim' + ' to Azure: ' + str(e))
                print('Error')

            if rims_added:
                rim_lookup = azure.get_dataframe_from_sql('Rim', ['RimId', 'RimId#'])
                rim_lookup = rim_lookup.dropna(how='any')
                azure.data_engine.execute("""ALTER TABLE Rim DROP COLUMN RimId#""")

            # Inspection
            try:
                query = """select * from [Inspection]"""
                df = pd.read_sql(query, local_engine)
                if not df.empty:
                    df['CreatedDate'] = df['CreatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df['UpdatedDate'] = df['UpdatedDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df = pd.merge(df, parent_account_lookup, how='left').drop(['ParentAccountId#'], 1)
                    df = pd.merge(df, location_lookup, how='left').drop(['LocationId#'], 1)
                    df = pd.merge(df, vehicle_lookup, how='left').drop(['VehicleId#'], 1)
                    df = pd.merge(df, tire_lookup, how='left').drop(['TireId#'], 1)
                    if rims_added:
                        df = pd.merge(df, rim_lookup, how='left').drop(['RimId#'], 1)
                    else:
                        df = df.rename(columns={'RimId#': 'RimId'})
                        df['RimId'] = np.nan

                    df.drop_duplicates(subset=['InspectionId'], inplace=True)
                    df = df.drop('InspectionId', 1)
                    azure.add_df_to_table(df, 'Inspection')

                self.progress = 6 / total
            except Exception as e:
                self.log_err('Error when adding ' + 'Inspection' + ' to Azure: ' + str(e))
                print('Error')

            # VehicleEvents
            try:
                query = """select * from [VehicleEvents]"""
                df = pd.read_sql(query, local_engine)
                df = df.rename(columns={'User': '[User]'})
                if not df.empty:
                    df['EventDate'] = df['EventDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df = pd.merge(df, vehicle_lookup, how='left').drop(['VehicleId#'], 1)
                    df.drop_duplicates(subset=['EventId#'], inplace=True)
                    try:
                        azure.data_engine.execute("""ALTER TABLE VehicleEvents ADD EventId# INT NULL""")
                    except Exception as e:
                        print(e)

                    azure.add_df_to_table(df, 'VehicleEvents')

                self.progress = 7 / total
            except Exception as e:
                self.log_err('Error when adding ' + 'VehicleEvents' + ' to Azure: ' + str(e))
                print('Error')

            azure.data_engine.execute("""ALTER TABLE VehicleEvents DROP COLUMN EventId#""")

            # TireEvents
            try:
                query = """select * from [TireEvents]"""
                df = pd.read_sql(query, local_engine)
                df = df.rename(columns={'User': '[User]'})
                if not df.empty:
                    df['EventDate'] = df['EventDate'].apply(lambda x: x[:-3] if pd.notnull(x) else x)
                    df = pd.merge(df, tire_lookup, how='left').drop(['TireId#'], 1)
                    df.drop_duplicates(subset=['EventId#'], inplace=True)
                    try:
                        azure.data_engine.execute("""ALTER TABLE TireEvents ADD EventId# INT NULL""")
                    except Exception as e:
                        print(e)

                    azure.add_df_to_table(df, 'TireEvents')

                self.progress = 8 / total
            except Exception as e:
                self.log_err('Error when adding ' + 'TireEvents' + ' to Azure: ' + str(e))
                print('Error')

            azure.data_engine.execute("""ALTER TABLE TireEvents DROP COLUMN EventId#""")


        except Exception as e:
            self.log_err('Error in accessing Azure: ' + str(e))


if __name__ == '__main__':
    print('Run Database Manager.py to get the GUI!')
    pass
