import 'csv_table.dart';

class MdbReader {
  Future<List<String>> listTables(String databasePath) {
    throw StateError('Reading local .mdb files via mdbtools is not supported in the web browser.');
  }

  Future<int> countTable(String databasePath, String table) {
    throw StateError('Reading local .mdb files via mdbtools is not supported in the web browser.');
  }

  Future<CsvTable> exportTable(String databasePath, String table) {
    throw StateError('Reading local .mdb files via mdbtools is not supported in the web browser.');
  }
}
