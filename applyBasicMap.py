# This script applies some basic string matching to attempt to generate maps. This is the second step. After this,
# mapping must be done by hand.

import pandas as pd
import os
import shutil


def check_sub(string, string_list):
    string = str(string)
    string_list = list(string_list)
    string_list.sort(key=lambda s: abs(len(string) - len(s)))
    for x in string_list:
        if str(x) in string:
            return x
        if string in str(x):
            return x

    return False


def applyBasicMap():
    directory = 'LookUpValues'
    azureDirectory = 'CurrentAzureValues'
    mapDirectory = 'LookUpMappers'

    try:
        shutil.rmtree(mapDirectory)
        os.makedirs(mapDirectory)
    except Exception as e:
        print('Cannot remove directory: ' + str(e))

    num = 1
    for csv in os.listdir(directory):
        try:
            if csv == 'RemovalReason.csv':
                raise ValueError('Removal Reasons require special treatment...')
            if csv == 'TireSize.csv':
                raise ValueError('Tire Sizes require special treatment...')
            if csv == 'VehicleModel.csv':
                raise ValueError('Vehicle Models require special treatment...')

            print(str(num) + '/' + str(len(os.listdir(directory))) + ' : ' + csv)
            csv_path = os.path.join(directory, csv)
            map_path = os.path.join(mapDirectory, csv)
            azure_path = os.path.join(azureDirectory, csv)
            df = pd.read_csv(csv_path)
            df['Map'] = ''
            new_val = pd.read_csv(azure_path)
            new_val['New Value'] = new_val['New Value'].apply(lambda x: str(x))
            new_normal = new_val['New Value']
            new_upper = new_val['New Value'].str.upper()
            new_1 = dict(zip(new_upper, new_normal))
            new_no_spaces = new_upper.apply(lambda x: x.strip())
            new_2 = dict(zip(new_no_spaces, new_normal))
            new_no_spaces2 = new_no_spaces.apply(lambda x: x.replace(' ', ''))
            new_3 = dict(zip(new_no_spaces2, new_normal))
            new_no_special = new_no_spaces2.apply(lambda x: ''.join(l for l in x if l.isalnum()))
            new_4 = dict(zip(new_no_special, new_normal))
            new_data = []

            for index, row in df.iterrows():
                new_row = row.copy()
                if new_row['Value'] in new_1.keys():
                    new_row['Map'] = new_1[new_row['Value']]
                elif new_row['Value'].strip() in new_2.keys():
                    new_row['Map'] = new_2[new_row['Value'].strip()]
                elif new_row['Value'].replace(' ', '') in new_3.keys():
                    new_row['Map'] = new_3[new_row['Value'].replace(' ', '')]
                elif ''.join(l for l in new_row['Value'].replace(' ', '') if l.isalnum()) in new_4.keys():
                    new_row['Map'] = new_4[''.join(l for l in new_row['Value'].replace(' ', '') if l.isalnum())]
                # elif check_sub(new_row['Value'], new_1.keys()):
                #     new_row['Map'] = new_1[check_sub(new_row['Value'], new_1.keys())]
                # elif check_sub(new_row['Value'].strip(), new_2.keys()):
                #     new_row['Map'] = new_2[check_sub(new_row['Value'].strip(), new_2.keys())]
                # elif check_sub(new_row['Value'].replace(' ', ''), new_3.keys()):
                #     new_row['Map'] = new_3[check_sub(new_row['Value'].replace(' ', ''), new_3.keys())]
                else:
                    new_row['Map'] = ''

                new_data.append(new_row.values)

            df_new = pd.DataFrame(new_data, columns=df.columns.tolist()).reset_index()
            df_new = df_new[['Value', 'Map']]
            df_new.to_csv(map_path, index=False, encoding='utf-8')
            num += 1
        except Exception as e:
            print(str(e))
            num += 1

    # Removal Reasons have extra special mapper!!!
    print("Removal Reasons...")
    rmv = os.path.join(directory, 'RemovalReason.csv')
    mapRmv = os.path.join(mapDirectory, 'RemovalReason.csv')
    mapper = pd.read_excel(os.path.join('Mapping Information','Removal reason mappings.xlsx'))
    mapper['Removal Reason'] = mapper['Removal Reason'].str.upper()
    new_normal = mapper['Removal Reason']
    new_upper = mapper['Removal Reason'].str.upper()
    new_1 = dict(zip(new_upper, new_normal))
    new_no_spaces = new_upper.apply(lambda x: str(x).strip())
    new_2 = dict(zip(new_no_spaces, new_normal))
    new_no_spaces2 = new_no_spaces.apply(lambda x: str(x).replace(' ', ''))
    new_3 = dict(zip(new_no_spaces2, new_normal))
    new_no_special = new_no_spaces2.apply(lambda x: ''.join(l for l in str(x) if l.isalnum()))
    new_4 = dict(zip(new_no_special, new_normal))
    new_data = []

    df = pd.read_csv(rmv)
    for index, row in df.iterrows():
        new_row = row.copy()
        if new_row['Value'] in new_1.keys():
            new_row['Map'] = new_1[new_row['Value']]
        elif new_row['Value'].strip() in new_2.keys():
            new_row['Map'] = new_2[new_row['Value'].strip()]
        elif new_row['Value'].replace(' ', '') in new_3.keys():
            new_row['Map'] = new_3[new_row['Value'].replace(' ', '')]
        elif ''.join(l for l in new_row['Value'] if l.isalnum()) in new_4.keys():
            new_row['Map'] = new_4[''.join(l for l in new_row['Value'] if l.isalnum())]
        else:
            new_row['Map'] = ''

        new_data.append(new_row.values)

    df_new = pd.DataFrame(new_data, columns=['Value', 'Map']).reset_index()
    mapper = mapper.rename(columns={'Removal Reason': 'Map'})
    df_new = df_new.merge(mapper, how='left')
    df_new.drop('Map', axis=1, inplace=True)
    df_new = df_new.rename(columns={'Removal Code': 'Map'})
    df_new.drop_duplicates(inplace=True)
    df_new[['Value', 'Map']].to_csv(mapRmv, index=False, encoding='utf-8')

    # Tire Sizes have extra special mapper!!!
    print("Tire Sizes...")
    csv_path = os.path.join(directory, 'TireSize.csv')
    azure_path = os.path.join(azureDirectory, 'TireSize.csv')
    map_path = os.path.join(mapDirectory, 'TireSize.csv')
    df = pd.read_csv(csv_path)

    tire_path = os.path.join(os.getcwd(), 'Mapping Information', 'Tire_Size_Manufacturer_Mapper.xlsx') #
    tire_mapper_df = pd.read_excel(tire_path)
    tire_mapper_df['Size'] = tire_mapper_df['Size'].str.upper()
    tire_mapper_df['Manufacturer'] = tire_mapper_df['Manufacturer'].str.upper()
    tire_mapper_df['New Size'] = tire_mapper_df['New Size'].str.upper()
    tire_mapper_df['New Manufacturer'] = tire_mapper_df['New Manufacturer'].str.upper()

    df = df.merge(tire_mapper_df, how='left')
    df1 = df[pd.isnull(df['New Size'])].copy()
    df1['Old Size'] = df1['Size']
    df1['Old Manufacturer'] = df1['Manufacturer']
    df2 = df[pd.notnull(df['New Size'])].copy()
    df2['Old Size'] = df2['Size']
    df2['Old Manufacturer'] = df2['Manufacturer']
    df2['Size'] = df2['New Size']
    df2['Manufacturer'] = df2['New Manufacturer']
    df = pd.concat([df1, df2])

    df['New Size'] = ''
    df['New Manufacturer'] = ''

    new_val = pd.read_csv(azure_path)
    new_val['Size'] = new_val['Size'].apply(lambda x: str(x))
    new_val['Manufacturer'] = new_val['Manufacturer'].apply(lambda x: str(x))

    new_normal_size = new_val['Size']
    new_normal_manufacturer = new_val['Manufacturer']

    new_upper_size = new_val['Size'].str.upper()
    new_upper_manufacturer = new_val['Manufacturer'].str.upper()

    new_1_size = dict(zip(new_upper_size, new_normal_size))
    new_1_manufacturer = dict(zip(new_upper_manufacturer, new_normal_manufacturer))

    new_no_spaces_size = new_upper_size.apply(lambda x: x.strip())
    new_no_spaces_manufacturer = new_upper_manufacturer.apply(lambda x: x.strip())

    new_2_size = dict(zip(new_no_spaces_size, new_normal_size))
    new_2_manufacturer = dict(zip(new_no_spaces_manufacturer, new_normal_manufacturer))

    new_no_spaces2_size = new_no_spaces_size.apply(lambda x: x.replace(' ', ''))
    new_no_spaces2_manufacturer = new_no_spaces_manufacturer.apply(lambda x: x.replace(' ', ''))

    new_3_size = dict(zip(new_no_spaces2_size, new_normal_size))
    new_3_manufacturer = dict(zip(new_no_spaces2_manufacturer, new_normal_manufacturer))

    new_no_special_size = new_no_spaces2_size.apply(lambda x: ''.join(l for l in x if l.isalnum()))
    new_no_special_manufacturer = new_no_spaces2_manufacturer.apply(lambda x: ''.join(l for l in x if l.isalnum()))

    new_4_size = dict(zip(new_no_special_size, new_normal_size))
    new_4_manufacturer = dict(zip(new_no_special_manufacturer, new_normal_manufacturer))

    new_data = []

    for index, row in df.iterrows():
        new_row = row.copy()
        new_row['Size'] = str(new_row['Size'])
        new_row['Manufacturer'] = str(new_row['Manufacturer'])
        found = False
        if new_row['Size'] in new_1_size.keys():
            new_row['New Size'] = new_1_size[new_row['Size']]
        elif new_row['Size'].strip() in new_2_size.keys():
            new_row['New Size'] = new_2_size[new_row['Size'].strip()]
        elif new_row['Size'].replace(' ', '') in new_3_size.keys():
            new_row['New Size'] = new_3_size[new_row['Size'].replace(' ', '')]
        elif ''.join(l for l in new_row['Size'].replace(' ', '') if l.isalnum()) in new_4_size.keys():
            new_row['New Size'] = new_4_size[''.join(l for l in new_row['Size'].replace(' ', '') if l.isalnum())]

        if new_row['New Size'] != '':
            if new_row['Manufacturer'] in new_1_manufacturer.keys():
                new_row['New Manufacturer'] = new_1_manufacturer[new_row['Manufacturer']]
            elif new_row['Manufacturer'].strip() in new_2_manufacturer.keys():
                new_row['New Manufacturer'] = new_2_manufacturer[new_row['Manufacturer'].strip()]
            elif new_row['Manufacturer'].replace(' ', '') in new_3_manufacturer.keys():
                new_row['New Manufacturer'] = new_3_manufacturer[new_row['Manufacturer'].replace(' ', '')]
            elif ''.join(l for l in new_row['Manufacturer'].replace(' ', '') if l.isalnum()) in new_4_manufacturer.keys():
                new_row['New Manufacturer'] = new_4_manufacturer[''.join(l for l in new_row['Manufacturer'].replace(' ', '') if l.isalnum())]

            if new_row['New Manufacturer'] != '':
                found = True

        if not found:
            new_row['New Size'] = ''
            new_row['New Manufacturer'] = ''

        new_data.append(new_row.values)

    df_new = pd.DataFrame(new_data, columns=df.columns.tolist()).reset_index()
    df_new = df_new[['Old Size', 'Old Manufacturer', 'New Size', 'New Manufacturer']]
    df_new = df_new.rename(columns={'Old Size': 'Size', 'Old Manufacturer': 'Manufacturer'})
    df_new.to_csv(map_path, index=False, encoding='utf-8')


    # Tire Types have a mapper as well
    print("Tire Types...")
    csv_path = os.path.join(directory, 'TireType.csv')
    azure_path = os.path.join(azureDirectory, 'TireType.csv')
    map_path = os.path.join(mapDirectory, 'TireType.csv')
    df = pd.read_csv(csv_path).rename(columns={'Value': 'Type'})

    tire_type_path = os.path.join(os.getcwd(), 'Mapping Information', 'Tire_Type_Mapper.xlsx') #
    tire_type_mapper_df = pd.read_excel(tire_type_path)
    tire_type_mapper_df['Type'] = tire_type_mapper_df['Type'].str.upper()
    tire_type_mapper_df['New Type'] = tire_type_mapper_df['New Type'].str.upper()

    df = df.merge(tire_type_mapper_df, how='left')
    df1 = df[pd.isnull(df['New Type'])].copy()
    df1['Old Type'] = df1['Type']
    df2 = df[pd.notnull(df['New Type'])].copy()
    df2['Old Type'] = df2['Type']
    df2['Type'] = df2['New Type'].str.upper()
    df = pd.concat([df1, df2]) #

    df['New Type'] = ''

    new_val = pd.read_csv(azure_path).rename(columns={'New Value': 'Type'})
    new_val['Type'] = new_val['Type'].apply(lambda x: str(x))

    new_normal_type = new_val['Type']
    new_upper_type = new_val['Type'].str.upper()

    new_1_type = dict(zip(new_upper_type, new_normal_type))
    new_no_spaces_type = new_upper_type.apply(lambda x: x.strip())
    new_2_type = dict(zip(new_no_spaces_type, new_normal_type))
    new_no_spaces2_type = new_no_spaces_type.apply(lambda x: x.replace(' ', ''))
    new_3_type = dict(zip(new_no_spaces2_type, new_normal_type))
    new_no_special_type = new_no_spaces2_type.apply(lambda x: ''.join(l for l in x if l.isalnum()))
    new_4_type = dict(zip(new_no_special_type, new_normal_type))

    new_data = []

    for index, row in df.iterrows():
        new_row = row.copy()
        new_row['Type'] = str(new_row['Type'])
        found = False
        if new_row['Type'] in new_1_type.keys():
            new_row['New Type'] = new_1_type[new_row['Type']]
        elif new_row['Type'].strip() in new_2_type.keys():
            new_row['New Type'] = new_2_type[new_row['Type'].strip()]
        elif new_row['Type'].replace(' ', '') in new_3_type.keys():
            new_row['New Type'] = new_3_type[new_row['Type'].replace(' ', '')]
        elif ''.join(l for l in new_row['Type'].replace(' ', '') if l.isalnum()) in new_4_type.keys():
            new_row['New Type'] = new_4_type[''.join(l for l in new_row['Type'].replace(' ', '') if l.isalnum())]

        if new_row['New Type'] != '':
            found = True

        if not found:
            new_row['New Type'] = ''

        new_data.append(new_row.values)

    df_new = pd.DataFrame(new_data, columns=df.columns.tolist()).reset_index()
    df_new = df_new[['Old Type', 'New Type']]
    df_new = df_new.rename(columns={'Old Type': 'Value', 'New Type': 'Map'})
    df_new.to_csv(map_path, index=False, encoding='utf-8')


    # Vehicle Models have the make attached!!!
    print('Vehicle Models...')
    csv_path = os.path.join(directory, 'VehicleModel.csv')
    azure_path = os.path.join(azureDirectory, 'VehicleModel.csv')
    map_path = os.path.join(mapDirectory, 'VehicleModel.csv')
    edwin_path = os.path.join(os.getcwd(), 'Mapping Information', 'Copy of VehicleModel review 2018.xlsx')
    edwin_df = pd.read_excel(edwin_path)
    edwin_df = edwin_df[pd.isnull(edwin_df['Note'])]
    edwin_df = edwin_df[pd.notnull(edwin_df['New Model'])]
    edwin_df = edwin_df[pd.notnull(edwin_df['New Manufacturer'])]
    edwin_df = edwin_df.drop(['Note'], axis=1)
    df = pd.read_csv(csv_path)
    new_val = pd.read_csv(azure_path)
    new_val['Model'] = new_val['Model'].apply(lambda x: str(x))
    new_val['Manufacturer'] = new_val['Manufacturer'].apply(lambda x: str(x))
    new_val['Type'] = new_val['Type'].apply(lambda x: str(x))

    df = df.merge(edwin_df, how='left')
    df2 = df[pd.isnull(df['New Manufacturer'])].copy()
    df2['PreEdwin Manufacturer'] = df2['Manufacturer']
    df2['PreEdwin Model'] = df2['Model']
    df2['PreEdwin Type'] = df2['Type']
    df3 = df[pd.notnull(df['New Manufacturer'])].copy()
    df3['PreEdwin Manufacturer'] = df3['Manufacturer']
    df3['PreEdwin Model'] = df3['Model']
    df3['PreEdwin Type'] = df3['Type']
    df3['Manufacturer'] = df3['New Manufacturer'].str.upper()
    df3['Model'] = df3['New Model'].str.upper()
    df3['Type'] = df3['New Type'].str.upper()

    df = pd.concat([df2, df3])
    df['New Model'] = ''
    df['New Manufacturer'] = ''
    df['New Type'] = ''

    new_normal_model = new_val['Model']
    new_normal_manufacturer = new_val['Manufacturer']
    new_normal_type = new_val['Type']

    new_upper_model = new_val['Model'].str.upper()
    new_upper_manufacturer = new_val['Manufacturer'].str.upper()
    new_upper_type = new_val['Type'].str.upper()

    new_1_model = dict(zip(new_upper_model, new_normal_model))
    new_1_manufacturer = dict(zip(new_upper_manufacturer, new_normal_manufacturer))
    new_1_type = dict(zip(new_upper_type, new_normal_type))

    new_no_spaces_model = new_upper_model.apply(lambda x: x.strip())
    new_no_spaces_manufacturer = new_upper_manufacturer.apply(lambda x: x.strip())
    new_no_spaces_type = new_upper_type.apply(lambda x: x.strip())

    new_2_model = dict(zip(new_no_spaces_model, new_normal_model))
    new_2_manufacturer = dict(zip(new_no_spaces_manufacturer, new_normal_manufacturer))
    new_2_type = dict(zip(new_no_spaces_type, new_normal_type))

    new_no_spaces2_model = new_no_spaces_model.apply(lambda x: x.replace(' ', ''))
    new_no_spaces2_manufacturer = new_no_spaces_manufacturer.apply(lambda x: x.replace(' ', ''))
    new_no_spaces2_type = new_no_spaces_type.apply(lambda x: x.replace(' ', ''))

    new_3_model = dict(zip(new_no_spaces2_model, new_normal_model))
    new_3_manufacturer = dict(zip(new_no_spaces2_manufacturer, new_normal_manufacturer))
    new_3_type = dict(zip(new_no_spaces2_type, new_normal_type))

    new_no_special_model = new_no_spaces2_model.apply(lambda x: ''.join(l for l in x if l.isalnum()))
    new_no_special_manufacturer = new_no_spaces2_manufacturer.apply(lambda x: ''.join(l for l in x if l.isalnum()))
    new_no_special_type = new_no_spaces2_type.apply(lambda x: ''.join(l for l in x if l.isalnum()))

    new_4_model = dict(zip(new_no_special_model, new_normal_model))
    new_4_manufacturer = dict(zip(new_no_special_manufacturer, new_normal_manufacturer))
    new_4_type = dict(zip(new_no_special_type, new_normal_type))

    new_data = []

    for index, row in df.iterrows():
        # Fix cat.
        new_row = row.copy()
        new_row['Model'] = str(new_row['Model'])
        new_row['Manufacturer'] = str(new_row['Manufacturer'])
        if new_row['Manufacturer'] == 'CAT':
            new_row['Manufacturer'] = 'CATERPILLAR'
        new_row['Type'] = str(new_row['Type'])
        found = False
        if new_row['Model'] in new_1_model.keys():
            new_row['New Model'] = new_1_model[new_row['Model']]
        elif new_row['Model'].strip() in new_2_model.keys():
            new_row['New Model'] = new_2_model[new_row['Model'].strip()]
        elif new_row['Model'].replace(' ', '') in new_3_model.keys():
            new_row['New Model'] = new_3_model[new_row['Model'].replace(' ', '')]
        elif ''.join(l for l in new_row['Model'].replace(' ', '') if l.isalnum()) in new_4_model.keys():
            new_row['New Model'] = new_4_model[''.join(l for l in new_row['Model'].replace(' ', '') if l.isalnum())]
        # elif check_sub(new_row['Model'], new_1_model.keys()):
        #     new_row['New Model'] = new_1_model[check_sub(new_row['Model'], new_1_model.keys())]
        # elif check_sub(new_row['Model'].strip(), new_2_model.keys()):
        #     new_row['New Model'] = new_2_model[check_sub(new_row['Model'].strip(), new_2_model.keys())]
        # elif check_sub(new_row['Model'].replace(' ', ''), new_3_model.keys()):
        #     new_row['New Model'] = new_3_model[check_sub(new_row['Model'].replace(' ', ''), new_3_model.keys())]


        if new_row['New Model'] != '':
            if new_row['Manufacturer'] in new_1_manufacturer.keys():
                new_row['New Manufacturer'] = new_1_manufacturer[new_row['Manufacturer']]
            elif str(new_row['Manufacturer']).strip() in new_2_manufacturer.keys():
                new_row['New Manufacturer'] = new_2_manufacturer[new_row['Manufacturer'].strip()]
            elif new_row['Manufacturer'].replace(' ', '') in new_3_manufacturer.keys():
                new_row['New Manufacturer'] = new_3_manufacturer[new_row['Manufacturer'].replace(' ', '')]
            elif ''.join(l for l in new_row['Manufacturer'].replace(' ', '') if l.isalnum()) in new_4_manufacturer.keys():
                new_row['New Manufacturer'] = new_4_manufacturer[''.join(l for l in new_row['Manufacturer'].replace(' ', '') if l.isalnum())]

            if new_row['New Manufacturer'] != '':
                found = True

        if new_row['Type'] in new_1_type.keys():
            new_row['New Type'] = new_1_type[new_row['Type']]
        elif new_row['Type'].strip() in new_2_type.keys():
            new_row['New Type'] = new_2_type[new_row['Type'].strip()]
        elif new_row['Type'].replace(' ', '') in new_3_type.keys():
            new_row['New Type'] = new_3_type[new_row['Type'].replace(' ', '')]
        elif ''.join(l for l in new_row['Type'].replace(' ', '') if l.isalnum()) in new_4_type.keys():
            new_row['New Type'] = new_4_type[''.join(l for l in new_row['Type'].replace(' ', '') if l.isalnum())]

        if not found:
            new_row['New Model'] = ''
            new_row['New Manufacturer'] = ''
            new_row['New Type'] = ''

        new_data.append(new_row.values)

    df_new = pd.DataFrame(new_data, columns=df.columns.tolist()).reset_index()
    df_new = df_new[['PreEdwin Model', 'PreEdwin Manufacturer', 'PreEdwin Type', 'New Model', 'New Manufacturer', 'New Type']]
    df_new = df_new.rename(columns={'PreEdwin Model': 'Model', 'PreEdwin Manufacturer': 'Manufacturer', 'PreEdwin Type': 'Type'})
    df_new.to_csv(map_path, index=False, encoding='utf-8')

if __name__ == '__main__':
    applyBasicMap()