import 'package:emtrack_migration/csv_table.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('keeps commas that sit inside quotes', () {
    final table = tableFromCsv('vehicles', 'Manufacturer,Configuration\nASTRA,"3 axles,6 tires (222)"\n');
    expect(table.columns, ['Manufacturer', 'Configuration']);
    expect(table.rows.single, ['ASTRA', '3 axles,6 tires (222)']);
  });

  test('counts a row as mapped when a New column is filled', () {
    final table = tableFromCsv('sizes', 'Size,New Size\n59/80R63,59/80R63\nOLD,\n');
    expect(table.mappedCount, 1);
    expect(table.rowIsMapped(table.rows[1]), isFalse);
  });
}
