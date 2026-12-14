import 'package:flutter/foundation.dart';

import 'csv_table.dart';
import 'migration_controller.dart';

class PlantUser {
  const PlantUser({
    required this.id,
    required this.name,
    required this.password,
    required this.secLevel,
    required this.lastLogin,
  });

  final String id;
  final String name;
  final String password;
  final String secLevel;
  final String lastLogin;
}

class AppSession extends ChangeNotifier {
  PlantUser? current;
  bool checking = false;
  String? message;

  Future<bool> signIn(MigrationController jobs, String name, String password) async {
    checking = true;
    message = null;
    notifyListeners();
    try {
      final table = await jobs.tableData('USERS');
      final user = _match(table, name.trim(), password);
      if (user == null) {
        message = 'That name or password does not match a plant user.';
        return false;
      }
      current = user;
      message = null;
      return true;
    } catch (error) {
      message = '$error'.replaceFirst('Bad state: ', '');
      return false;
    } finally {
      checking = false;
      notifyListeners();
    }
  }

  bool confirmPassword(String password) => current != null && current!.password == password;

  void signOut() {
    current = null;
    message = null;
    notifyListeners();
  }

  PlantUser? _match(CsvTable table, String name, String password) {
    int indexOf(String column) => table.columns.indexWhere((item) => item.toLowerCase() == column.toLowerCase());
    final id = indexOf('UserID');
    final user = indexOf('UserName');
    final pw = indexOf('UserPW');
    final sec = indexOf('SecLevel');
    final last = indexOf('LastLogin');
    String cell(List<String> row, int index) => index >= 0 && index < row.length ? row[index].trim() : '';
    for (final row in table.rows) {
      final matchesUser = cell(row, user).toLowerCase() == name.toLowerCase();
      final matchesId = cell(row, id).toLowerCase() == name.toLowerCase();
      if (!matchesUser && !matchesId) continue;
      if (cell(row, pw) != password) return null;
      return PlantUser(
        id: cell(row, id),
        name: cell(row, user),
        password: cell(row, pw),
        secLevel: cell(row, sec),
        lastLogin: cell(row, last),
      );
    }
    return null;
  }
}
