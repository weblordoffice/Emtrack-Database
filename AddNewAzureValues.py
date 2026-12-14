# Script to add our new look up values to the proper look up tables. This is the final step in adding new look ups. At
# this point, if the getDataToMap.py script is run, it will now have updated values.

import os
import pandas as pd
from otrecodrive.database.AzureSQLServer import AzureSQL

def addAzureValues():
    # ======================================================================================================================
    azure_cred = pd.read_csv('Azure.txt', header=None)
    azure = AzureSQL(azure_cred[0].to_string(index=False), azure_cred[1].to_string(index=False),
                     azure_cred[2].to_string(index=False), azure_cred[3].to_string(index=False))
    azure.setup()

    newValuesDirectory = 'New Look Up Table Values'

    # # Debug cleaning.
    # azure.data_engine.execute("""DELETE FROM [VehicleModel] WHERE ModelId > 2333""")
    # azure.data_engine.execute("""DELETE FROM [TireSize] WHERE TireSizeId > 1480""")

    # ======================================================================================================================
    # For TireType
    query = """select ManufacturerId from [{0}]""".format('TireManufacturer')
    df = pd.read_sql(query, azure.get_connection())
    df['TypeName'] = 'Unknown'
    df['ActiveFlag'] = 1
    df = df.rename(columns={'ManufacturerId': 'TireManufacturerId'})

    query = """select * from [{0}]""".format('TireType')
    old = pd.read_sql(query, azure.get_connection())
    old = old[['TireManufacturerId', 'TypeName', 'ActiveFlag']]
    new = pd.merge(df, old.drop_duplicates(), how='left', indicator=True)
    new = new[new['_merge'] == 'left_only'].drop('_merge', axis=1)

    print(new)
    if not new.empty:
        azure.add_df_to_table(new, 'TireType')

    # ======================================================================================================================
    # For TireSizes
    query = """select * from [{0}]""".format('TireSize')
    df = pd.read_sql(query, azure.get_connection())
    old = df[['TireSizeName', 'TireManufacturerId']]
    old['TireSizeName'] = old['TireSizeName'].str.upper()
    df = pd.read_csv(os.path.join(os.getcwd(), newValuesDirectory, 'TireSize.csv'))
    df = df.rename(columns={'Size':'TireSizeName', 'Manufacturer':'ManufacturerName'})
    df['ManufacturerName'] = df['ManufacturerName'].str.upper()
    query = """select * from [{0}]""".format('TireManufacturer')
    mans = pd.read_sql(query, azure.get_connection())[['ManufacturerName', 'ManufacturerId']]
    mans['ManufacturerName'] = mans['ManufacturerName'].str.upper()
    df = pd.merge(df, mans, how='left').drop('ManufacturerName', axis=1)
    df = df.rename(columns={'ManufacturerId':'TireManufacturerId'})
    df_no_man = df.copy().drop('TireManufacturerId', axis=1)
    df_no_man = df_no_man.drop_duplicates()
    df_no_man['TireManufacturerId'] = None
    new = pd.merge(df, old.drop_duplicates(), how='left', indicator=True)
    new = new[new['_merge'] == 'left_only'].drop('_merge', axis=1)
    new = new[new['TireManufacturerId'].notnull()]
    new['ActiveFlag'] = 1
    new_no_man = pd.merge(df_no_man, old.drop_duplicates()[pd.isnull(old['TireManufacturerId'])], how='left', indicator=True)
    new_no_man = new_no_man[new_no_man['_merge'] == 'left_only'].drop('_merge', axis=1)
    new_no_man['ActiveFlag'] = 1
    print(new)
    print(new_no_man)
    if not new.empty:
        azure.add_df_to_table(new, 'TireSize')

    if not new_no_man.empty:
        azure.add_df_to_table(new_no_man, 'TireSize')


    # ======================================================================================================================
    # For Vehicle Make/Model/Type
    query = """SELECT * FROM [{0}]""".format('VehicleManufacturer')
    df = pd.read_sql(query, azure.get_connection())
    old = df['ManufacturerName'].str.upper().tolist()
    df = pd.read_csv(os.path.join(os.getcwd(), newValuesDirectory, 'VehicleModel.csv'))
    new = [x for x in df['Manufacturer'] if str(x).upper() not in old]
    new = pd.DataFrame(new, columns=['ManufacturerName'])
    new.drop_duplicates(inplace=True)
    new = new[pd.notnull(new['ManufacturerName'])]
    new['ActiveFlag'] = 1
    print(new)
    if not new.empty:
        azure.add_df_to_table(new, 'VehicleManufacturer')

    query = """SELECT * FROM [{0}]""".format('VehicleManufacturer')
    manufacturer_df = pd.read_sql(query, azure.get_connection())[['ManufacturerId', 'ManufacturerName']]
    manufacturer_df['ManufacturerName'] = manufacturer_df['ManufacturerName'].str.upper()
    query = """SELECT * FROM [{0}]""".format('VehicleType')
    old = pd.read_sql(query, azure.get_connection())
    old['TypeName'] = old['TypeName'].str.upper()
    old['ManufacturerId'] = old['ManufacturerId'].apply(lambda x: int(x) if pd.notnull(x) else x)
    old = old[['TypeName', 'ManufacturerId']].values.tolist()
    df_copy = df.copy()[['Type', 'Manufacturer']]
    df_copy['Manufacturer'] = df_copy['Manufacturer'].str.upper()
    df_copy = df_copy.rename(columns={'Manufacturer': 'ManufacturerName'}).merge(manufacturer_df, how='left').drop(['ManufacturerName'], axis=1)
    df_copy['ManufacturerId'] = df_copy['ManufacturerId'].apply(lambda x: int(x) if pd.notnull(x) else x)
    new = [x for x in df_copy.values.tolist() if x not in old]
    new = pd.DataFrame(new, columns=['TypeName', 'ManufacturerId'])
    new['ActiveFlag'] = 1
    new.drop_duplicates(inplace=True)
    new = new[pd.notnull(new['TypeName'])]
    new = new[pd.notnull(new['ManufacturerId'])]

    print(new)
    if not new.empty:
        azure.add_df_to_table(new, 'VehicleType')

    query = """SELECT * FROM [{0}]""".format('VehicleManufacturer')
    manufacturer_df = pd.read_sql(query, azure.get_connection())[['ManufacturerId', 'ManufacturerName']]
    manufacturer_df['ManufacturerName'] = manufacturer_df['ManufacturerName'].str.upper()
    query = """SELECT * FROM [{0}]""".format('VehicleType')
    type_df = pd.read_sql(query, azure.get_connection())[['TypeName', 'TypeId', 'ManufacturerId']]
    type_df['TypeName'] = type_df['TypeName'].str.upper()
    query = """SELECT * FROM [{0}]""".format('AxleConfiguration')
    configuration_df = pd.read_sql(query, azure.get_connection())[['ConfigurationId', 'ConfigurationName', 'ActiveFlag']]
    configuration_df = configuration_df.loc[configuration_df['ActiveFlag'] != 0].drop('ActiveFlag', axis=1)
    configuration_df.to_csv('test.csv')
    query = """SELECT * FROM [{0}]""".format('VehicleModel')
    old = pd.read_sql(query, azure.get_connection())
    old['ModelName'] = old['ModelName'].str.upper()
    old['VehicleManufacturerId'] = old['VehicleManufacturerId'].apply(lambda x: int(x) if pd.notnull(x) else x)
    old['VehicleTypeID'] = old['VehicleTypeID'].apply(lambda x: int(x) if pd.notnull(x) else x)
    old['ConfigurationId'] = old['ConfigurationId'].apply(lambda x: int(x) if pd.notnull(x) else x)
    old = old[['ModelName', 'VehicleManufacturerId', 'VehicleTypeID', 'ConfigurationId']].values.tolist()
    df_copy = df.copy()[['Type', 'Manufacturer', 'Model', 'Configuration']]
    df_copy['Manufacturer'] = df_copy['Manufacturer'].str.upper()
    df_copy['Type'] = df_copy['Type'].str.upper()
    df_copy['Configuration'] = df_copy['Configuration'].apply(lambda x: str(x)[str(x).find("(")+1:str(x).find(")")])
    df_copy = df_copy.rename(columns={'Model': 'ModelName', 'Manufacturer': 'ManufacturerName', 'Type': 'TypeName', 'Configuration': 'ConfigurationName'}).merge(manufacturer_df, how='left').merge(type_df, how='left').merge(configuration_df, how='left').drop(['ManufacturerName', 'TypeName', 'ConfigurationName'], axis=1)[['ModelName', 'ManufacturerId', 'TypeId', 'ConfigurationId']]
    df_copy['ManufacturerId'] = df_copy['ManufacturerId'].apply(lambda x: int(x) if pd.notnull(x) else x)
    df_copy['TypeId'] = df_copy['TypeId'].apply(lambda x: int(x) if pd.notnull(x) else x)
    df_copy['ConfigurationId'] = df_copy['ConfigurationId'].apply(lambda x: int(x) if pd.notnull(x) else x)
    new = [x for x in df_copy.values.tolist() if x not in old]
    new = pd.DataFrame(new, columns=['ModelName', 'VehicleManufacturerId', 'VehicleTypeID', 'ConfigurationId'])
    new['ActiveFlag'] = 1
    new['VehDefId'] = 1
    new.drop_duplicates(inplace=True)
    new = new[pd.notnull(new['VehicleTypeID'])]
    new = new[pd.notnull(new['VehicleManufacturerId'])]
    new = new[pd.notnull(new['ConfigurationId'])]
    new = new[pd.notnull(new['ModelName'])]
    if not new.empty:
        azure.add_df_to_table(new, 'VehicleModel')

    # ======================================================================================================================
    # Other values for segment/operation/application
    query = "SELECT MarketSegmentId FROM MarketSegment WHERE MarketSegmentName = {0}".format("'Other'")
    msOther_id = azure.get_connection().execute(query).fetchone()
    if msOther_id is None:
        query = "INSERT INTO MarketSegment VALUES({0})".format("'Other'")
        azure.get_connection().execute(query)

    query = "SELECT MarketSegmentId FROM MarketSegment WHERE MarketSegmentName = {0}".format("'Other'")
    msOther_id = azure.get_connection().execute(query).fetchone()[0]

    query = "SELECT ApplicationTypeId FROM ApplicationType WHERE ApplicationTypeName = {0}".format("'Other'")
    atOther_id = azure.get_connection().execute(query).fetchone()
    if atOther_id is None:
        query = "INSERT INTO ApplicationType VALUES({0}, {1})".format("'Other'", msOther_id)
        azure.get_connection().execute(query)

    query = "SELECT Material.Material FROM Material WHERE MaterialName = {0} AND MarketSegmentId = {1}".format("'Other'", msOther_id)
    mOther_id = azure.get_connection().execute(query).fetchone()
    if mOther_id is None:
        query = "INSERT INTO Material VALUES({0}, {1})".format("'Other'", msOther_id)
        azure.get_connection().execute(query)

    query = "SELECT OperationTypeId FROM OperationType WHERE OperationTypetName = {0}".format("'Other'")
    otOther_id = azure.get_connection().execute(query).fetchone()
    if otOther_id is None:
        query = "INSERT INTO OperationType VALUES({0}, {1})".format("'Other'", msOther_id)
        azure.get_connection().execute(query)

    # ======================================================================================================================
    # Removal reasons.
    rmvRea = pd.read_excel(os.path.join('Mapping Information', 'Removal reason mappings.xlsx'))
    newVals = rmvRea['Removal Code'].drop_duplicates().values.tolist()
    newVals = [str(x)[5:] if str(x) != 'Unknown/Unclear' else str(x) for x in newVals]
    query = """SELECT ReasonName FROM TireRemovalReason"""
    old = pd.read_sql(query, azure.get_connection()).values.tolist()
    newVals = [x[:50] for x in newVals if (([x[:50]] not in old) and x != '')]
    new = pd.DataFrame(newVals, columns=['ReasonName'])
    new['ActiveFlag'] = 1
    print(new)
    if not new.empty:
        azure.add_df_to_table(new, 'TireRemovalReason')

    # ======================================================================================================================

if __name__ == '__main__':
    addAzureValues()

