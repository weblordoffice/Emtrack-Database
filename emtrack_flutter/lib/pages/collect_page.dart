import 'package:flutter/material.dart';

import '../collect_job.dart';
import '../migration_controller.dart';
import '../widgets/section.dart';

class CollectPage extends StatelessWidget {
  const CollectPage({super.key, required this.jobs});

  final MigrationController jobs;

  @override
  Widget build(BuildContext context) {
    final pad = pagePadding(context);
    return PageFrame(
      title: '1. Collect values',
      subtitle: 'getDataToMap.py builds the lookup tables from the plant database.',
      child: ListView(
        padding: EdgeInsets.fromLTRB(pad, 0, pad, 16),
        children: [
          const Text('Output tables', style: TextStyle(fontWeight: FontWeight.w700, color: Color(0xFF163026))),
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
          FilledButton(
            onPressed: jobs.busy ? null : () => _run(context),
            child: const Text('Collect from the open database'),
          ),
          const SizedBox(height: 12),
          Text(jobs.collected.isEmpty ? 'Nothing collected yet.' : '${jobs.collected.length} tables collected.'),
        ],
      ),
    );
  }

  Future<void> _run(BuildContext context) async {
    if (jobs.mdbTables.length < 2) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Open the Access database from Home first.')),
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
