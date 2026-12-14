import 'csv_table.dart';

class CollectJob {
  List<CsvTable> fromDatabase(Map<String, CsvTable> source) {
    CsvTable table(String name) => source[name] ?? CsvTable(name: name, columns: const [], rows: const []);

    return [
      _vehicleModel(table('VEHMAN'), table('VEHTYPE'), table('VEHDEF')),
      _tireSize(table('TIREMAN'), table('TIRESIZE'), table('Tires')),
      _values('TireIndCode', table('INDCODE'), 'IndCode'),
      _values('RimSize', table('RimSize'), 'RimSize'),
      _values('RimManufacturer', table('RimMan'), 'RimMan'),
      _values('RimType', table('RimType'), 'RimType'),
      _values('RimValveType', table('RimValve'), 'Valve'),
      _values('InspectionCasingCond', table('CasingCond'), 'CasingCond'),
      _values('InspectionWearCond', table('WEARCOND'), 'WearCond'),
      _values('RemovalReason', table('RMVCODE'), 'RmvCode'),
      _values('Compound', table('COMPOUND'), 'Compound'),
      _values('Plycode', table('PLYCODE'), 'Plycode'),
      _values('TireType', table('TIRETYPE'), 'Type'),
    ];
  }

  CsvTable _vehicleModel(CsvTable manufacturers, CsvTable types, CsvTable definitions) {
    final men = {for (final row in manufacturers.rows) _cell(manufacturers, row, 'VManID'): _cell(manufacturers, row, 'VehMan')};
    final typeNames = {for (final row in types.rows) _cell(types, row, 'TypeID'): _cell(types, row, 'TypeDesc')};
    final seen = <String>{};
    final rows = <List<String>>[];
    for (final row in definitions.rows) {
      final manufacturer = (men[_cell(definitions, row, 'VManID')] ?? '').toUpperCase();
      final model = _cell(definitions, row, 'VehMod').toUpperCase();
      final type = (typeNames[_cell(definitions, row, 'TypeID')] ?? '').toUpperCase();
      if (seen.add('$manufacturer|$model|$type')) {
        rows.add([manufacturer, model, type]);
      }
    }
    rows.sort((a, b) => a.join().compareTo(b.join()));
    return CsvTable(name: 'VehicleModel', columns: const ['Manufacturer', 'Model', 'Type'], rows: rows);
  }

  CsvTable _tireSize(CsvTable manufacturers, CsvTable sizes, CsvTable tires) {
    final men = {for (final row in manufacturers.rows) _cell(manufacturers, row, 'TManID'): _cell(manufacturers, row, 'TireMan')};
    final sizeNames = {for (final row in sizes.rows) _cell(sizes, row, 'TSizeID'): _cell(sizes, row, 'TSize')};
    final seen = <String>{};
    final rows = <List<String>>[];
    for (final row in tires.rows) {
      final size = (sizeNames[_cell(tires, row, 'TSizeID')] ?? '').toUpperCase();
      final manufacturer = (men[_cell(tires, row, 'TManID')] ?? '').toUpperCase();
      if (size.isEmpty && manufacturer.isEmpty) continue;
      if (seen.add('$size|$manufacturer')) rows.add([size, manufacturer]);
    }
    rows.sort((a, b) => a.join().compareTo(b.join()));
    return CsvTable(name: 'TireSize', columns: const ['Size', 'Manufacturer'], rows: rows);
  }

  CsvTable _values(String name, CsvTable source, String column) {
    final seen = <String>{};
    final rows = <List<String>>[];
    for (final row in source.rows) {
      final value = _cell(source, row, column).toUpperCase();
      if (value.isEmpty || !seen.add(value)) continue;
      rows.add([value]);
    }
    rows.sort((a, b) => a.first.compareTo(b.first));
    return CsvTable(name: name, columns: const ['Value'], rows: rows);
  }

  String _cell(CsvTable table, List<String> row, String column) {
    final index = table.columns.indexWhere((name) => name.toLowerCase() == column.toLowerCase());
    if (index < 0 || index >= row.length) return '';
    return row[index].trim();
  }
}

CsvTable applyBasicMap(CsvTable source, List<String> azureValues) {
  final normal = <String, String>{};
  final stripped = <String, String>{};
  final noSpace = <String, String>{};
  final alnum = <String, String>{};
  for (final value in azureValues) {
    final cleaned = value.trim();
    if (cleaned.isEmpty) continue;
    final upper = cleaned.toUpperCase();
    normal.putIfAbsent(upper, () => cleaned);
    stripped.putIfAbsent(upper.trim(), () => cleaned);
    final compact = upper.replaceAll(' ', '');
    noSpace.putIfAbsent(compact, () => cleaned);
    alnum.putIfAbsent(compact.replaceAll(RegExp(r'[^A-Z0-9]'), ''), () => cleaned);
  }

  String mapped(String value) {
    final upper = value.toUpperCase();
    return normal[upper] ??
        stripped[upper.trim()] ??
        noSpace[upper.replaceAll(' ', '')] ??
        alnum[upper.replaceAll(' ', '').replaceAll(RegExp(r'[^A-Z0-9]'), '')] ??
        '';
  }

  final valueIndex = source.columns.indexWhere((name) => name.toLowerCase() == 'value');
  final rows = <List<String>>[
    for (final row in source.rows)
      [
        valueIndex >= 0 && valueIndex < row.length ? row[valueIndex] : (row.isEmpty ? '' : row.first),
        mapped(valueIndex >= 0 && valueIndex < row.length ? row[valueIndex] : (row.isEmpty ? '' : row.first)),
      ],
  ];
  return CsvTable(name: source.name, columns: const ['Value', 'Map'], rows: rows);
}
