import 'package:flutter/material.dart';

import '../migration_controller.dart';
import '../widgets/csv_grid.dart';
import '../widgets/section.dart';

class TablesPage extends StatelessWidget {
  const TablesPage({super.key, required this.jobs});

  final MigrationController jobs;

  @override
  Widget build(BuildContext context) {
    final pad = pagePadding(context);
    return PageFrame(
      title: 'All tables',
      subtitle: jobs.mdbTables.isEmpty
          ? 'Open an Access file from Home to list its tables.'
          : '${jobs.mdbTables.length} tables in the open database.',
      child: jobs.mdbTables.isEmpty
          ? const Center(child: Text('No database is open.'))
          : ListView.builder(
              padding: EdgeInsets.fromLTRB(pad, 0, pad, 12),
              itemCount: jobs.mdbTables.length,
              itemBuilder: (context, index) {
                final name = jobs.mdbTables[index];
                final count = jobs.tableCounts[name];
                return Card(
                  child: ListTile(
                    leading: Container(
                      width: 36,
                      height: 36,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(color: const Color(0xFFE5F3EB), borderRadius: BorderRadius.circular(8)),
                      child: const Icon(Icons.table_chart_outlined, color: Color(0xFF1F7A4D), size: 18),
                    ),
                    title: Text(name),
                    subtitle: Text(count == null ? 'Not counted' : '$count rows'),
                    onTap: () {
                      jobs.showTable(name);
                      Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => _OpenTable(jobs: jobs, name: name)));
                    },
                  ),
                );
              },
            ),
    );
  }
}

class _OpenTable extends StatelessWidget {
  const _OpenTable({required this.jobs, required this.name});

  final MigrationController jobs;
  final String name;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: jobs,
      builder: (context, _) {
        final table = jobs.activeTable;
        final ready = table != null && table.name == name;
        return Scaffold(
          appBar: AppBar(title: Text(name)),
          body: ready
              ? Padding(padding: const EdgeInsets.all(12), child: CsvGrid(table: table, rows: table.rows))
              : const Center(child: CircularProgressIndicator(color: Colors.black)),
        );
      },
    );
  }
}
