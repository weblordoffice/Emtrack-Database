import 'package:flutter/material.dart';

import '../collect_job.dart';
import '../csv_table.dart';
import '../migration_controller.dart';
import '../widgets/csv_grid.dart';
import '../widgets/section.dart';

class CollectPage extends StatelessWidget {
  const CollectPage({super.key, required this.jobs});

  final MigrationController jobs;

  @override
  Widget build(BuildContext context) {
    final pad = pagePadding(context);
    return PageFrame(
      title: 'Collect lookups',
      subtitle: 'Extracts standardized lookup tables from the open database.',
      child: ListView(
        padding: EdgeInsets.fromLTRB(pad, 0, pad, 16),
        children: [
          const Text('Target lookup tables', style: TextStyle(fontWeight: FontWeight.w700, color: Color(0xFF163026))),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final name in [
                'VehicleModel',
                'TireSize',
                'TireIndCode',
                'RimSize',
                'RimManufacturer',
                'RimType',
                'RimValveType',
                'InspectionCasingCond',
                'InspectionWearCond',
                'RemovalReason',
                'Compound',
                'Plycode',
                'TireType',
              ])
                Chip(label: Text(name)),
            ],
          ),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: jobs.busy ? null : () => _run(context),
            icon: const Icon(Icons.download_outlined, size: 18),
            label: const Text('Collect from open database'),
          ),
          const SizedBox(height: 12),
          Text(
            jobs.collected.isEmpty ? 'Nothing collected yet.' : '${jobs.collected.length} tables collected:',
            style: const TextStyle(fontWeight: FontWeight.w700, color: Color(0xFF163026)),
          ),
          const SizedBox(height: 8),
          for (final table in jobs.collected)
            Card(
              child: ListTile(
                leading: Container(
                  width: 36,
                  height: 36,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(color: const Color(0xFFE5F3EB), borderRadius: BorderRadius.circular(8)),
                  child: const Icon(Icons.table_chart_outlined, color: Color(0xFF1F7A4D), size: 18),
                ),
                title: Text(table.name, style: const TextStyle(fontWeight: FontWeight.w600)),
                subtitle: Text('${table.rows.length} rows · ${table.columns.length} columns'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(builder: (_) => _CollectedPreview(table: table)),
                ),
              ),
            ),
        ],
      ),
    );
  }

  Future<void> _run(BuildContext context) async {
    if (jobs.mdbTables.length < 2) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Open an Access (.mdb) database from Home first.')),
      );
      return;
    }
    if (jobs.backendSessionId != null) {
      await jobs.collectFromBackend();
      return;
    }
    final source = {
      for (final name in jobs.mdbTables) name: await jobs.tableData(name),
    };
    jobs.setCollected(CollectJob().fromDatabase(source));
  }
}

class _CollectedPreview extends StatelessWidget {
  const _CollectedPreview({required this.table});

  final CsvTable table;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(table.name)),
      body: Padding(
        padding: const EdgeInsets.all(12),
        child: CsvGrid(table: table, rows: table.rows),
      ),
    );
  }
}
