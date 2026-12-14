import 'package:flutter_test/flutter_test.dart';

import 'package:emtrack_migration/main.dart';

void main() {
  testWidgets('Login opens after the splash', (WidgetTester tester) async {
    await tester.pumpWidget(const EmTrackApp());
    expect(find.text('EmTrack'), findsOneWidget);
    await tester.pump(const Duration(milliseconds: 1800));
    expect(find.text('Sign in'), findsOneWidget);
    expect(find.text('Welcome back'), findsOneWidget);
  });
}
