import 'package:flutter/material.dart';

import '../migration_controller.dart';
import '../widgets/section.dart';

class MergerPage extends StatelessWidget {
  const MergerPage({super.key, required this.jobs});

  final MigrationController jobs;

  @override
  Widget build(BuildContext context) {
    final pad = pagePadding(context);
    return PageFrame(
      title: '4. Merge databases',
      subtitle: 'EmTrackMerger.py opens this same Database Manager, then merges the local file into Azure.',
      child: ListView(
        padding: EdgeInsets.fromLTRB(pad, 0, pad, 16),
        children: [
          const Card(
            child: Padding(
              padding: EdgeInsets.all(14),
              child: Text(
                'The merge still runs in Python. On the phone, Send Local to Azure on the Home page checks the SQLite file and records the target.',
              ),
            ),
          ),
          const SizedBox(height: 12),
          Text(jobs.status),
        ],
      ),
    );
  }
}
