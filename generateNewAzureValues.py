# Collects all of the values that need added to azure.

import pandas as pd
import os

new_values_dir = 'New Look Up Table Values'
mapping_info_dir = 'Mapping Information'

def generateAzureValues():
    # Tire Sizes
    xl = pd.ExcelFile(os.path.join(mapping_info_dir, 'Tires sizes and designs-3283 tires-May 2017.xlsx'))
    master_list = []
    for i in xl.sheet_names:
        df = xl.parse(i)
        try:
            df = df['Size']
        except:
            df = df['size']

        df = pd.DataFrame(df)
        df['Manufacturer'] = ''.join([x for x in i if (x.isalpha() or x == ' ')])
        df['Manufacturer'] = df['Manufacturer'].apply(lambda x: x.lower().title())

        master_list.extend(df.values.tolist())

    df = pd.DataFrame(master_list, columns=['Size', 'Manufacturer'])
    df = df.drop_duplicates()
    df = df.loc[pd.notnull(df['Size'])]
    df = pd.concat([df, pd.DataFrame([{'Size': 'Unknown', 'Manufacturer': ''}])], ignore_index=True)
    df.to_csv(os.path.join(new_values_dir, 'TireSize.csv'), index=False)

    # Vehicle Make/Model/Type
    df = pd.read_excel(os.path.join(mapping_info_dir, 'EMT IV - Vehicles list 01-2018 REV01.xlsx')).drop(['#'], axis=1)
    master_list = []
    for index, row in df.iterrows():
        row['model'] = str(row['model'])
        master_list.append(row.values.tolist())
        if row['Serie'] != '-':
            row['model'] = str(row['model']) + ' ' + str(row['Serie'])
            master_list.append(row.values.tolist())

    df = pd.DataFrame(master_list, columns=['Manufacturer', 'Type', 'Model', 'Series', 'Configuration'])
    df.drop('Series', axis=1, inplace=True)

    # edwin_df = pd.read_excel(os.path.join(mapping_info_dir, 'Copy of VehicleModel review 2018.xlsx'))
    # edwin_df = edwin_df[pd.isnull(edwin_df['Note'])]
    # edwin_df = edwin_df[pd.notnull(edwin_df['New Model'])]
    # edwin_df = edwin_df[pd.notnull(edwin_df['New Manufacturer'])]
    # edwin_df = edwin_df.drop(['Note'], axis=1)
    # edwin_df = edwin_df[['New Manufacturer', 'New Type', 'New Model']]
    #
    # config_map = pd.read_excel(os.path.join(mapping_info_dir, 'Type Configurations.xlsx'))
    #
    # edwin_df = edwin_df.merge(config_map, how='left')
    # edwin_df['New Manufacturer'] = edwin_df['New Manufacturer'].str.upper()
    # edwin_df['New Model'] = edwin_df['New Model'].str.upper()
    # edwin_df['Configuration'] = edwin_df['Configuration'].fillna('2 axles,4 tires (22)')

    edwin_df = pd.read_excel(os.path.join(mapping_info_dir, 'Eric\'s Updated List.xlsx'))
    edwin_df = edwin_df[pd.notnull(edwin_df['New Type'])]
    edwin_df = edwin_df[pd.notnull(edwin_df['New Model'])]
    edwin_df = edwin_df[pd.notnull(edwin_df['New Manufacturer'])]
    edwin_df = edwin_df[pd.notnull(edwin_df['Configuration'])]
    edwin_df = edwin_df.rename(columns={'New Type': 'Type', 'New Model': 'Model', 'New Manufacturer': 'Manufacturer'})

    df = pd.concat([df, edwin_df])
    df.drop_duplicates(inplace=True)
    df.to_csv(os.path.join(new_values_dir, 'VehicleModel.csv'), index=False, encoding='utf-8')

if __name__ == '__main__':
    generateAzureValues()