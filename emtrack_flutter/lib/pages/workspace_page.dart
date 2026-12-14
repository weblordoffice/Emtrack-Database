import 'dart:io';

import 'package:flutter/material.dart';

import '../nav.dart';
import '../widgets/section.dart';

class WorkspacePage extends StatelessWidget {
  const WorkspacePage({super.key});

  static const folders = <String, List<String>>{
    'Databases': ['Access .mdb files that getDataToMap.py and EmTrackMerger.py read. This folder is empty right now.'],
    'CompletedDatabases': ['Where a finished .mdb would be moved. Empty right now. The rename in EmTrackMerger is commented out.'],
    'FailedDatabases': ['EmTrackMerger moves a database here when that file fails. Empty right now.'],
    'Logs': ['AccessToCSV writes Logs/<date>-log.txt. Empty right now.'],
    'Tables': ['AccessToCSV dump_table_to_csv and dump_database_to_csv write CSV here. Empty right now.'],
    'Non-Added Values': ['AccessToCSV writes <database>.xlsx and master_nonadd.xlsx for rows that were not added. Empty right now.'],
    'NewDBs': ['Folder is on disk. No Python script reads or writes it.'],
    'LookUpMappers': [
      'Compound.csv',
      'InspectionCasingCond.csv',
      'InspectionWearCond.csv',
      'Plycode.csv',
      'RemovalReason.csv',
      'RimManufacturer.csv',
      'RimSize.csv',
      'RimType.csv',
      'RimValveType.csv',
      'TireIndCode.csv',
      'TireSize.csv',
      'TireType.csv',
      'VehicleModel.csv',
    ],
    'LookUpValues': [
      'Compound.csv',
      'InspectionCasingCond.csv',
      'InspectionWearCond.csv',
      'Plycode.csv',
      'RemovalReason.csv',
      'RimManufacturer.csv',
      'RimSize.csv',
      'RimType.csv',
      'RimValveType.csv',
      'TireIndCode.csv',
      'TireSize.csv',
      'TireType.csv',
      'VehicleModel.csv',
    ],
    'CurrentAzureValues': [
      'Compound.csv',
      'InspectionCasingCond.csv',
      'InspectionWearCond.csv',
      'Plycode.csv',
      'RemovalReason.csv',
      'RimManufacturer.csv',
      'RimSize.csv',
      'RimType.csv',
      'RimValveType.csv',
      'TireIndCode.csv',
      'TireSize.csv',
      'TireType.csv',
      'VehicleModel.csv',
    ],
    'New Look Up Table Values': [
      'TireSize.csv',
      'VehicleModel.csv',
    ],
    'Mapping Information': [
      'Bias tire.xlsx',
      'Copy of VehicleModel review 2018.xlsx',
      'Copy of Vehicles types current  proposal(2).xlsx',
      'EMT IV - Vehicles list 01-2018 REV01.xlsx',
      "Eric's Updated List.xlsx",
      'Removal reason mappings.xlsx',
      'Removal reason mappings_orig.xlsx',
      'Tire sizes ETRTO-ISO-TRA-JATMA stand 2012.xlsx',
      'Tire_Size_Manufacturer_Mapper.xlsx',
      'Tire_Type_Mapper.xlsx',
      'Tires sizes EMT III database 11-2017 REV01.xlsx',
      'Tires sizes and designs-3283 tires-May 2017.xlsx',
      'Type Configurations.xlsx',
      'machine brand overview from existing EM track data.xlsx',
    ],
  };

  @override
  Widget build(BuildContext context) {
    final pad = pagePadding(context);
    return PageFrame(
      title: 'Project folders',
      subtitle: 'Every folder next to the Python scripts, and every file that is in it.',
      child: ListView(
        padding: EdgeInsets.fromLTRB(pad, 0, pad, 16),
        children: [
          for (final entry in folders.entries) ...[
            Padding(
              padding: const EdgeInsets.only(top: 12, bottom: 6),
              child: Text('${entry.key}  ·  ${_liveCount(entry.key)}', style: const TextStyle(fontWeight: FontWeight.w700)),
            ),
            Card(
              child: Column(
                children: [
                  for (final file in entry.value)
                    ListTile(
                      dense: true,
                      leading: const Icon(Icons.insert_drive_file_outlined, color: Colors.black, size: 18),
                      title: Text(file),
                    ),
                ],
              ),
            ),
          ],
          const Padding(
            padding: EdgeInsets.only(top: 16, bottom: 6),
            child: Text('Code, not a data folder', style: TextStyle(fontWeight: FontWeight.w700)),
          ),
          const Card(
            child: Column(
              children: [
                ListTile(
                  dense: true,
                  title: Text('otrecodrive/database'),
                  subtitle: Text('AbstractSQLServer.py, BaseSQLServer.py, AzureSQLServer.py. The scripts use this to talk to Azure SQL.'),
                ),
                ListTile(
                  dense: true,
                  title: Text('otrecodrive/profiles'),
                  subtitle: Text('Only an empty package file. No profile data.'),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _liveCount(String name) {
    final dir = Directory('$projectRoot/$name');
    if (!dir.existsSync()) return 'included in the app';
    final count = dir.listSync().whereType<File>().length;
    return '$count files on this Mac';
  }
}
