import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:emtrack_migration/lookup_store.dart';
import 'package:emtrack_migration/main.dart';
import 'package:emtrack_migration/migration_controller.dart';
import 'package:emtrack_migration/pages/manager_page.dart';
import 'package:emtrack_migration/tour_prefs.dart';

void main() {
  testWidgets('Login opens after the splash', (WidgetTester tester) async {
    await tester.pumpWidget(const EmTrackApp());
    expect(find.text('EmTrack'), findsOneWidget);
    await tester.pump(const Duration(milliseconds: 1800));
    expect(find.text('Sign in'), findsOneWidget);
    expect(find.text('Welcome back'), findsOneWidget);
  });

  testWidgets('ManagerPage renders cleanly on 360px mobile viewport', (WidgetTester tester) async {
    markGuidedTourCompleted();
    await tester.binding.setSurfaceSize(const Size(360, 780));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final store = LookupStore();
    final jobs = MigrationController();
    addTearDown(() {
      store.dispose();
      jobs.dispose();
    });

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ManagerPage(store: store, jobs: jobs),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Migration Workspace'), findsOneWidget);
    expect(find.text('Upload Legacy Access Database (.mdb)'), findsOneWidget);
    expect(find.text('Select .mdb File'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
