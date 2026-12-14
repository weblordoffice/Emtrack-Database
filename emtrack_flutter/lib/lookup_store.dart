import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import 'lookup_repository.dart';

class LookupStore extends ChangeNotifier {
  LookupStore() {
    load();
  }

  List<LookupBundle> bundles = [];
  bool loading = true;
  String? error;

  int get tableCount =>
      bundles.fold(0, (sum, bundle) => sum + bundle.tables.length);

  int get rowCount => bundles.fold(0, (sum, bundle) => sum + bundle.rowCount);

  LookupBundle? bundle(String id) {
    for (final item in bundles) {
      if (item.set.id == id) return item;
    }
    return null;
  }

  Future<void> load() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      bundles = await LookupRepository().load(rootBundle);
    } catch (caught) {
      error = '$caught';
      bundles = [];
    } finally {
      loading = false;
      notifyListeners();
    }
  }
}
