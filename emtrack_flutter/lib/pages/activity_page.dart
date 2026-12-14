import 'package:flutter/material.dart';

import '../migration_controller.dart';
import '../widgets/section.dart';

class ActivityPage extends StatelessWidget {
  const ActivityPage({super.key, required this.jobs});

  final MigrationController jobs;

  @override
  Widget build(BuildContext context) {
    final pad = pagePadding(context);
    return PageFrame(
      title: 'Activity',
      subtitle: jobs.log.isEmpty ? 'Nothing has run yet.' : '${jobs.log.length} notes from this session.',
      child: jobs.log.isEmpty
          ? const Center(child: Text('Ready'))
          : ListView.builder(
              padding: EdgeInsets.fromLTRB(pad, 0, pad, 16),
              itemCount: jobs.log.length,
              itemBuilder: (context, index) {
                final entry = jobs.log[index];
                final clock = '${entry.time.hour.toString().padLeft(2, '0')}:${entry.time.minute.toString().padLeft(2, '0')}';
                return Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Card(
                    child: ListTile(
                      leading: const Icon(Icons.check_circle_outline, color: Color(0xFF1F7A4D)),
                      title: Text(entry.message),
                      trailing: Text(clock, style: const TextStyle(color: Color(0xFF5E6F66), fontWeight: FontWeight.w600)),
                    ),
                  ),
                );
              },
            ),
    );
  }
}
