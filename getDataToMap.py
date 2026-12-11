# Script that digs through the old EmTrack databases and finds all values that need a map. This is step one to creating
# new mappings.

import AccessToCSV
import os
import pandas as pd
import shutil
from otrecodrive.database.AzureSQLServer import AzureSQL


def getDataTopMap():
    directory = 'LookUpValues'
    azureDirectory = 'CurrentAzureValues'
    files = os.listdir(os.path.join(os.getcwd(), 'Databases'))
    files = [os.path.join(os.path.join(os.getcwd(), 'Databases'), x)
             for x in files if x[-4:] == '.mdb']
    azure_cred = pd.read_csv('Azure.txt', header=None)
    azure = AzureSQL(azure_cred[0].to_string(index=False), azure_cred[1].to_string(index=False),
                     azure_cred[2].to_string(index=False), azure_cred[3].to_string(index=False))
    azure.setup()

    try:
        try:
            shutil.rmtree(directory)
            shutil.rmtree(azureDirectory)
        except Exception as e:
            print('Cannot remove directory: ' + str(e))

        os.makedirs(directory)
        os.makedirs(azureDirectory)

        print('Collecting data ... ')

        for mdb in range(len(files)):

            print(str(mdb + 1) + '/' + str(len(files)) + ' : ' + os.path.basename(files[mdb]))

            atc = AccessToCSV.AccessToCSV(files[mdb])

            # For ManufacturerId (Vehicle)
            query = """select * from [{0}]""".format('VEHMAN')
            df = pd.read_sql(query, atc.connection)
            s1 = df['VManID']
            s2 = df['VehMan']
            vdf = pd.concat([s1, s2], axis=1)

            # For TypeId (Vehicle)
            query = """select * from [{0}]""".format('VEHTYPE')
            df = pd.read_sql(query, atc.connection)
            s1 = df['TypeID']
            s2 = df['TypeDesc']
            tdf = pd.concat([s1, s2], axis=1)

            # For ModelId (Vehicle)
            query = """select * from [{0}]""".format('VEHDEF')
            df = pd.read_sql(query, atc.connection)
            s1 = df['VManID']
            s2 = df['VehMod']
            s3 = df['TypeID']
            df = pd.concat([s1, s2, s3], axis=1)
            df = pd.merge(df, vdf, how='left')
            df = pd.merge(df, tdf, how='left')
            df = df[['VehMan', 'VehMod', 'TypeDesc']]
            df.to_csv(os.path.join(directory, 'VehicleModel.csv'), mode='a', header=['Manufacturer', 'Model', 'Type'], index=False,
                      encoding='utf-8')

            # For IndCode (Tire)
            query = """select * from [{0}]""".format('INDCODE')
            df = pd.read_sql(query, atc.connection)
            df = df['IndCode']
            df.to_csv(os.path.join(directory, 'TireIndCode.csv'), mode='a', header=['Value'], index=False,
                      encoding='utf-8')

            # For ManufactuererId (Tire)
            query = """select * from [{0}]""".format('TIREMAN')
            df = pd.read_sql(query, atc.connection)
            mdf = df[['TireMan', 'TManID']]

            # For SizeId (Tire)
            query = """select * from [{0}]""".format('TIRESIZE')
            df = pd.read_sql(query, atc.connection)
            sdf = df[['TSize', 'TSizeID']]
            query = """SELECT * FROM [{0}]""".format('Tires')
            df = pd.read_sql(query, atc.connection)[['TManID', 'TSizeID']]
            df.drop_duplicates(inplace=True)
            df = pd.merge(df, mdf, how='left')
            df = pd.merge(df, sdf, how='left')
            df = df[['TSize', 'TireMan']]
            df.to_csv(os.path.join(directory, 'TireSize.csv'), mode='a', header=['Size', 'Manufacturer'], index=False,
                      encoding='utf-8')

            # For SizeId (Rim)
            query = """select * from [{0}]""".format('RimSize')
            df = pd.read_sql(query, atc.connection)
            df = df['RimSize']
            df.to_csv(os.path.join(directory, 'RimSize.csv'), mode='a', header=['Value'], index=False, encoding='utf-8')

            # For ManufacturerId (Rim)
            query = """select * from [{0}]""".format('RimMan')
            df = pd.read_sql(query, atc.connection)
            df = df['RimMan']
            df.to_csv(os.path.join(directory, 'RimManufacturer.csv'), mode='a', header=['Value'], index=False,
                      encoding='utf-8')

            # For TypeId (Rim)
            query = """select * from [{0}]""".format('RimType')
            df = pd.read_sql(query, atc.connection)
            df = df['RimType']
            df.to_csv(os.path.join(directory, 'RimType.csv'), mode='a', header=['Value'], index=False, encoding='utf-8')

            # For ValveTypeId (Rim)
            query = """select * from [{0}]""".format('RimValve')
            df = pd.read_sql(query, atc.connection)
            df = df['Valve']
            df.to_csv(os.path.join(directory, 'RimValveType.csv'), mode='a', header=['Value'], index=False,
                      encoding='utf-8')

            # For CasingCondId (Inspection)
            query = """select * from [{0}]""".format('CasingCond')
            df = pd.read_sql(query, atc.connection)
            df = df['CasingCond']
            df.to_csv(os.path.join(directory, 'InspectionCasingCond.csv'), mode='a', header=['Value'], index=False,
                      encoding='utf-8')

            # For WearCondId (Inspection)
            query = """select * from [{0}]""".format('WEARCOND')
            df = pd.read_sql(query, atc.connection)
            df = df['WearCond']
            df.to_csv(os.path.join(directory, 'InspectionWearCond.csv'), mode='a', header=['Value'], index=False,
                      encoding='utf-8')

            # Removal Reasons (Tire)
            query = """select * from [{0}]""".format('RMVCODE')
            df = pd.read_sql(query, atc.connection)
            df = df['RmvCode']
            df.to_csv(os.path.join(directory, 'RemovalReason.csv'), mode='a', header=['Value'], index=False,
                      encoding='utf-8')

            # Compound (Tire)
            query = """select * from [{0}]""".format('COMPOUND')
            df = pd.read_sql(query, atc.connection)
            df = df['Compound']
            df.to_csv(os.path.join(directory, 'Compound.csv'), mode='a', header=['Value'], index=False,
                      encoding='utf-8')

            # PlyId (Tire)
            query = """select * from [{0}]""".format('PLYCODE')
            df = pd.read_sql(query, atc.connection)
            df = df['Plycode'].apply(lambda x: str(x))
            df.to_csv(os.path.join(directory, 'Plycode.csv'), mode='a', header=['Value'], index=False,
                      encoding='utf-8')

            # For TypeId (Tire)
            query = """select * from [{0}]""".format('TIRETYPE')
            df = pd.read_sql(query, atc.connection)
            df = df['Type'].apply(lambda x: str(x))
            df.to_csv(os.path.join(directory, 'TireType.csv'), mode='a', header=['Value'], index=False,
                      encoding='utf-8')

        print('Removing duplicates and standardizing strings ... ')
        num = 1
        for csv in os.listdir(directory):
            try:
                print(str(num) + '/' + str(len(os.listdir(directory))) + ' : ' + csv)
                csv_path = os.path.join(directory, csv)
                df = pd.read_csv(csv_path)
                for i in df.columns.tolist():
                    df[i] = df[i].str.upper()

                df.drop_duplicates(inplace=True)
                df.to_csv(csv_path, index=False, encoding='utf-8')
                num += 1
            except Exception as e:
                print(str(e))
                num += 1

        print('Collecting new values in Azure ... ')

        # For ManufacturerId (Vehicle)
        query = """select * from [{0}]""".format('VehicleManufacturer')
        df = pd.read_sql(query, azure.get_connection())
        vdf = df[['ManufacturerId', 'ManufacturerName']].rename(columns={'ManufacturerId': 'VehicleManufacturerId'})

        # For TypeId (Vehicle)
        query = """select * from [{0}]""".format('VehicleType')
        df = pd.read_sql(query, azure.get_connection())
        tdf = df[['TypeId', 'TypeName']].rename(columns={'TypeId': 'VehicleTypeID'})

        # For ModelId (Vehicle)
        query = """select * from [{0}]""".format('VehicleModel')
        df = pd.read_sql(query, azure.get_connection())
        df = df[['ModelName', 'VehicleTypeID', 'VehicleManufacturerId']]
        df = pd.merge(df, vdf, how='left')
        df = pd.merge(df, tdf, how='left')
        df = df[['ModelName', 'ManufacturerName', 'TypeName']]
        df.to_csv(os.path.join(azureDirectory, 'VehicleModel.csv'), header=['Model', 'Manufacturer', 'Type'], index=False,
                  encoding='utf-8')

        # For ManufactuererId (Tire)
        query = """select * from [{0}]""".format('TireManufacturer')
        df = pd.read_sql(query, azure.get_connection())
        mdf = df[['ManufacturerId', 'ManufacturerName']].rename(columns={'ManufacturerId': 'TireManufacturerId'})

        # For SizeId (Tire)
        query = """select * from [{0}]""".format('TireSize')
        df = pd.read_sql(query, azure.get_connection())
        df = pd.merge(df, mdf, how='left')
        df = df[['TireSizeName', 'ManufacturerName']]
        df.to_csv(os.path.join(azureDirectory, 'TireSize.csv'), header=['Size', 'Manufacturer'], index=False, encoding='utf-8')

        # For TypeId (Tire)
        query = """select * from [{0}]""".format('TireType')
        df = pd.read_sql(query, azure.get_connection())
        df = df['TypeName']
        df.to_csv(os.path.join(azureDirectory, 'TireType.csv'), header=['New Value'], index=False, encoding='utf-8')

        # For SizeId (Rim)
        query = """select * from [{0}]""".format('RimSize')
        df = pd.read_sql(query, azure.get_connection())
        df = df['SizeName']
        df.to_csv(os.path.join(azureDirectory, 'RimSize.csv'), header=['New Value'], index=False, encoding='utf-8')

        # For ManufacturerId (Rim)
        query = """select * from [{0}]""".format('RimManufacturer')
        df = pd.read_sql(query, azure.get_connection())
        df = df['ManufacturerName']
        df.to_csv(os.path.join(azureDirectory, 'RimManufacturer.csv'), header=['New Value'], index=False,
                  encoding='utf-8')

        # For TypeId (Rim)
        query = """select * from [{0}]""".format('RimType')
        df = pd.read_sql(query, azure.get_connection())
        df = df['TypeName']
        df.to_csv(os.path.join(azureDirectory, 'RimType.csv'), header=['New Value'], index=False, encoding='utf-8')

        # For ValveTypeId (Rim)
        query = """select * from [{0}]""".format('RimValve')
        df = pd.read_sql(query, azure.get_connection())
        df = df['ValveName']
        df.to_csv(os.path.join(azureDirectory, 'RimValveType.csv'), header=['New Value'], index=False,
                  encoding='utf-8')

        # For CasingCondId (Inspection)
        query = """select * from [{0}]""".format('TireCasingCondition')
        df = pd.read_sql(query, azure.get_connection())
        df = df['CasingConditionName']
        df.to_csv(os.path.join(azureDirectory, 'InspectionCasingCond.csv'), header=['New Value'], index=False,
                  encoding='utf-8')

        # For WearCondId (Inspection)
        query = """select * from [{0}]""".format('TireWearCondition')
        df = pd.read_sql(query, azure.get_connection())
        df = df['WearConditionName']
        df.to_csv(os.path.join(azureDirectory, 'InspectionWearCond.csv'), header=['New Value'], index=False,
                  encoding='utf-8')

        # Removal Reasons (Tire)
        query = """select * from [{0}]""".format('TireRemovalReason')
        df = pd.read_sql(query, azure.get_connection())
        df = df['ReasonName']
        df.to_csv(os.path.join(azureDirectory, 'RemovalReason.csv'), header=['New Value'], index=False,
                  encoding='utf-8')

        # Compound (Tire)
        query = """select * from [{0}]""".format('TireCompound')
        df = pd.read_sql(query, azure.get_connection())
        df = df['CompoundName']
        df.to_csv(os.path.join(azureDirectory, 'Compound.csv'), header=['New Value'], index=False,
                  encoding='utf-8')

        # PlyCode (Tire)
        query = """select * from [{0}]""".format('TirePlyRating')
        df = pd.read_sql(query, azure.get_connection())
        df = df['RatingName'].apply(lambda x: str(x))
        df.to_csv(os.path.join(azureDirectory, 'Plycode.csv'), header=['New Value'], index=False,
                  encoding='utf-8')

        # IndCode (Tire)
        query = """select * from [{0}]""".format('TireIndCode')
        df = pd.read_sql(query, azure.get_connection())
        df = df['CodeName'].apply(lambda x: str(x))
        df.to_csv(os.path.join(azureDirectory, 'TireIndCode.csv'), header=['New Value'], index=False,
                  encoding='utf-8')


    except Exception as e:
        print(e)
