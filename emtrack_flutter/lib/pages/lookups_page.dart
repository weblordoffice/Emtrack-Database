import 'package:file_selector/file_selector.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../csv_table.dart';
import '../lookup_store.dart';
import '../migration_controller.dart';
import '../web_download.dart';
import '../widgets/csv_grid.dart';
import '../widgets/section.dart';

class LookupsPage extends StatefulWidget {
  const LookupsPage({super.key, required this.store, required this.jobs, required this.bundleId});

  final LookupStore store;
  final MigrationController jobs;
  final String bundleId;

  @override
  State<LookupsPage> createState() => _LookupsPageState();
}

class _LookupsPageState extends State<LookupsPage> {
  String? _name;
  String _query = '';

  @override
  Widget build(BuildContext context) {
    final bundle = widget.store.bundle(widget.bundleId);
    if (widget.store.loading && bundle == null) {
      return const Center(child: CircularProgressIndicator(color: Colors.black));
    }
    if (bundle == null) {
      return Center(child: Text(widget.store.error ?? 'This lookup set is not loaded.'));
    }
    final selected = bundle.tables.any((table) => table.name == _name) ? _name! : bundle.tables.first.name;
    final table = bundle.tables.firstWhere((item) => item.name == selected);
    final query = _query.trim().toLowerCase();
    final rows = [
      for (final row in table.rows)
        if (query.isEmpty || row.any((cell) => cell.toLowerCase().contains(query))) row,
    ];
    final pad = pagePadding(context);
    return PageFrame(
      title: bundle.set.title,
      subtitle: '${bundle.tables.length} tables · ${bundle.rowCount} rows. ${bundle.set.detail}',
      child: Padding(
        padding: EdgeInsets.fromLTRB(pad, 0, pad, 12),
        child: Column(
          children: [
            Row(
              children: [
                Expanded(
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      color: const Color(0xFFF7FAF8),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: const Color(0xFFD5E2DB)),
                    ),
                    child: DropdownButtonHideUnderline(
                      child: DropdownButton<String>(
                        value: selected,
                        isExpanded: true,
                        padding: const EdgeInsets.symmetric(horizontal: 8),
                        items: [
                          for (final item in bundle.tables)
                            DropdownMenuItem(value: item.name, child: Text(item.name, overflow: TextOverflow.ellipsis)),
                        ],
                        onChanged: (value) => setState(() {
                          _name = value;
                          _query = '';
                        }),
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                OutlinedButton(
                  onPressed: widget.jobs.busy ? null : () => _export(table),
                  child: const Text('Export'),
                ),
              ],
            ),
            const SizedBox(height: 8),
            TextField(
              decoration: const InputDecoration(hintText: 'Search this table', prefixIcon: Icon(Icons.search), isDense: true),
              onChanged: (value) => setState(() => _query = value),
            ),
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerLeft,
              child: Text('${rows.length} shown · ${table.columns.length} columns'),
            ),
            const SizedBox(height: 8),
            Expanded(child: Card(child: Padding(padding: const EdgeInsets.all(8), child: CsvGrid(table: table, rows: rows)))),
          ],
        ),
      ),
    );
  }

  Future<void> _export(CsvTable table) async {
    if (kIsWeb) {
      final dataUri = Uri.dataFromString(table.toCsv(), mimeType: 'text/csv').toString();
      triggerBrowserDownload(dataUri);
      return;
    }
    final location = await getSaveLocation(
      suggestedName: '${table.name.replaceAll(' ', '_')}.csv',
      acceptedTypeGroups: const [XTypeGroup(label: 'CSV', extensions: ['csv'])],
    );
    if (location == null || !mounted) return;
    await widget.jobs.exportTables([table], location.path);
  }
}
