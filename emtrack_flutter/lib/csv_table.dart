class CsvTable {
  CsvTable({required this.name, required this.columns, required this.rows});

  final String name;
  final List<String> columns;
  final List<List<String>> rows;

  List<int> get mapColumnIndexes {
    final indexes = <int>[];
    for (var i = 0; i < columns.length; i++) {
      final label = columns[i].trim().toLowerCase();
      if (label == 'map' || label.startsWith('new ')) {
        indexes.add(i);
      }
    }
    return indexes;
  }

  bool get hasMapColumns => mapColumnIndexes.isNotEmpty;

  bool rowIsMapped(List<String> row) {
    if (!hasMapColumns) return true;
    for (final index in mapColumnIndexes) {
      if (index < row.length && row[index].trim().isNotEmpty) return true;
    }
    return false;
  }

  int get mappedCount => rows.where(rowIsMapped).length;

  String toCsv() {
    String cell(String value) {
      if (value.contains(',') || value.contains('"') || value.contains('\n')) {
        return '"${value.replaceAll('"', '""')}"';
      }
      return value;
    }

    final lines = <String>[
      columns.map(cell).join(','),
      for (final row in rows) row.map(cell).join(','),
    ];
    return '${lines.join('\n')}\n';
  }
}

List<List<String>> parseCsv(String input) {
  final rows = <List<String>>[];
  final row = <String>[];
  final cell = StringBuffer();
  var inQuotes = false;

  for (var i = 0; i < input.length; i++) {
    final char = input[i];
    if (inQuotes) {
      if (char == '"') {
        if (i + 1 < input.length && input[i + 1] == '"') {
          cell.write('"');
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        cell.write(char);
      }
    } else if (char == '"') {
      inQuotes = true;
    } else if (char == ',') {
      row.add(cell.toString());
      cell.clear();
    } else if (char == '\n') {
      row.add(cell.toString());
      cell.clear();
      if (row.any((value) => value.isNotEmpty)) {
        rows.add(List<String>.of(row));
      }
      row.clear();
    } else if (char != '\r') {
      cell.write(char);
    }
  }

  if (cell.isNotEmpty || row.isNotEmpty) {
    row.add(cell.toString());
    if (row.any((value) => value.isNotEmpty)) {
      rows.add(List<String>.of(row));
    }
  }
  return rows;
}

CsvTable tableFromCsv(String name, String source) {
  final parsed = parseCsv(source);
  if (parsed.isEmpty) {
    return CsvTable(name: name, columns: const [], rows: const []);
  }
  final width = parsed.first.length;
  final rows = parsed.skip(1).map((row) {
    if (row.length == width) return row;
    if (row.length > width) return row.sublist(0, width);
    return [...row, ...List<String>.filled(width - row.length, '')];
  }).toList();
  return CsvTable(name: name, columns: parsed.first, rows: rows);
}

String prettyTableName(String fileName) {
  final base = fileName.replaceAll('.csv', '');
  return base.replaceAllMapped(
    RegExp(r'([a-z])([A-Z])'),
    (match) => '${match[1]} ${match[2]}',
  );
}
