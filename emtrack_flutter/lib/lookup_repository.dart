import 'package:flutter/services.dart';

import 'csv_table.dart';

class LookupSet {
  const LookupSet({
    required this.id,
    required this.title,
    required this.detail,
    required this.assetDir,
    required this.files,
  });

  final String id;
  final String title;
  final String detail;
  final String assetDir;
  final List<String> files;
}

class LookupBundle {
  const LookupBundle({required this.set, required this.tables});

  final LookupSet set;
  final List<CsvTable> tables;

  int get rowCount => tables.fold(0, (sum, table) => sum + table.rows.length);
}

const lookupFiles = [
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
];

const lookupSets = [
  LookupSet(
    id: 'mappers',
    title: 'Lookup mappers',
    detail: 'Old EmTrack values matched to the new Azure values.',
    assetDir: 'assets/lookups/mappers',
    files: lookupFiles,
  ),
  LookupSet(
    id: 'values',
    title: 'Source values',
    detail: 'Distinct values pulled from the Access databases that still need a map.',
    assetDir: 'assets/lookups/values',
    files: lookupFiles,
  ),
  LookupSet(
    id: 'azure',
    title: 'Current Azure values',
    detail: 'Values already present in the EmTrack 4 Azure lookup tables.',
    assetDir: 'assets/lookups/azure',
    files: lookupFiles,
  ),
  LookupSet(
    id: 'new',
    title: 'New Azure values',
    detail: 'Values prepared to be inserted into Azure before the merge.',
    assetDir: 'assets/lookups/new',
    files: ['TireSize.csv', 'VehicleModel.csv'],
  ),
];

class LookupRepository {
  Future<List<LookupBundle>> load(AssetBundle bundle) async {
    final loaded = <LookupBundle>[];
    for (final set in lookupSets) {
      final tables = <CsvTable>[];
      for (final file in set.files) {
        final source = await bundle.loadString('${set.assetDir}/$file');
        tables.add(tableFromCsv(prettyTableName(file), source));
      }
      loaded.add(LookupBundle(set: set, tables: tables));
    }
    return loaded;
  }
}
