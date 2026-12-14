import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'app_session.dart';
import 'lookup_store.dart';
import 'migration_controller.dart';
import 'nav.dart';
import 'plant_images.dart';
import 'platform_io.dart';
import 'pages/activity_page.dart';
import 'pages/azure_add_page.dart';
import 'pages/collect_page.dart';
import 'pages/images_page.dart';
import 'pages/login_page.dart';
import 'pages/lookups_page.dart';
import 'pages/manager_page.dart';
import 'pages/maps_page.dart';
import 'pages/merger_page.dart';
import 'pages/overview_page.dart';
import 'pages/pipeline_page.dart';
import 'pages/plant_page.dart';
import 'pages/splash_page.dart';
import 'pages/tables_page.dart';
import 'pages/workspace_page.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const EmTrackApp());
}

class EmTrackApp extends StatefulWidget {
  const EmTrackApp({super.key});

  @override
  State<EmTrackApp> createState() => _EmTrackAppState();
}

const defaultAccessDatabase = '/Users/binodyadav/Downloads/MW May 5.25.mdb';
const deviceUsersCsv = '/data/user/0/com.example.emtrack_migration/files/USERS.csv';

class _EmTrackAppState extends State<EmTrackApp> {
  final _store = LookupStore();
  final _jobs = MigrationController();
  final _session = AppSession();
  late final Listenable _tick = Listenable.merge([_store, _jobs, _session]);
  var _splashDone = false;

  @override
  void initState() {
    super.initState();
    _openPlantUsers();
  }

  Future<void> _openPlantUsers() async {
    if (fileExistsSync(defaultAccessDatabase)) {
      await _jobs.openMdb(defaultAccessDatabase);
      return;
    }
    if (fileExistsSync(deviceUsersCsv)) {
      await _jobs.openUsersCsv(deviceUsersCsv);
      return;
    }
    final csv = await rootBundle.loadString('assets/plant/USERS.csv');
    await _jobs.openUsersText(csv, source: 'assets/plant/USERS.csv');
    final bindingName = WidgetsBinding.instance.runtimeType.toString();
    if (!bindingName.contains('Test')) {
      await _jobs.connectBackendAndLoadDefault();
    }
  }

  @override
  void dispose() {
    _store.dispose();
    _jobs.dispose();
    _session.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'EmTrack',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: const ColorScheme.light(
          primary: Color(0xFF1F7A4D),
          onPrimary: Colors.white,
          surface: Colors.white,
          onSurface: Color(0xFF163026),
        ),
        scaffoldBackgroundColor: const Color(0xFFF3F6F4),
        dividerColor: const Color(0xFFE3EAE6),
        appBarTheme: const AppBarTheme(
          backgroundColor: Colors.white,
          foregroundColor: Color(0xFF163026),
          elevation: 0,
          scrolledUnderElevation: 0,
          centerTitle: false,
          titleTextStyle: TextStyle(color: Color(0xFF163026), fontSize: 18, fontWeight: FontWeight.w700),
        ),
        cardTheme: CardThemeData(
          color: Colors.white,
          elevation: 0,
          margin: const EdgeInsets.only(bottom: 10),
          shape: RoundedRectangleBorder(
            borderRadius: const BorderRadius.all(Radius.circular(16)),
            side: const BorderSide(color: Color(0xFFE3EAE6)),
          ),
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            backgroundColor: const Color(0xFF1F7A4D),
            foregroundColor: Colors.white,
            disabledBackgroundColor: const Color(0xFFB7C9BE),
            disabledForegroundColor: Colors.white,
            minimumSize: const Size.fromHeight(50),
            textStyle: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          ),
        ),
        outlinedButtonTheme: OutlinedButtonThemeData(
          style: OutlinedButton.styleFrom(
            backgroundColor: Colors.white,
            foregroundColor: const Color(0xFF163026),
            minimumSize: const Size(0, 48),
            side: const BorderSide(color: Color(0xFFD5E2DB)),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          ),
        ),
        navigationBarTheme: const NavigationBarThemeData(
          backgroundColor: Colors.white,
          indicatorColor: Color(0xFFE5F3EB),
          labelTextStyle: WidgetStatePropertyAll(TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Color(0xFF163026))),
          iconTheme: WidgetStatePropertyAll(IconThemeData(color: Color(0xFF1F7A4D))),
        ),
        chipTheme: const ChipThemeData(
          backgroundColor: Colors.white,
          selectedColor: Color(0xFFE5F3EB),
          side: BorderSide(color: Color(0xFFD5E2DB)),
          labelStyle: TextStyle(color: Color(0xFF163026), fontWeight: FontWeight.w600),
        ),
        inputDecorationTheme: const InputDecorationTheme(
          filled: true,
          fillColor: Color(0xFFF7FAF8),
          contentPadding: EdgeInsets.symmetric(horizontal: 14, vertical: 16),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.all(Radius.circular(12)),
            borderSide: BorderSide(color: Color(0xFFD5E2DB)),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.all(Radius.circular(12)),
            borderSide: BorderSide(color: Color(0xFFD5E2DB)),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.all(Radius.circular(12)),
            borderSide: BorderSide(color: Color(0xFF1F7A4D), width: 1.5),
          ),
        ),
      ),
      home: ListenableBuilder(
        listenable: _tick,
        builder: (context, _) {
          if (!_splashDone) {
            return SplashPage(jobs: _jobs, onDone: () => setState(() => _splashDone = true));
          }
          if (_session.current == null) {
            return LoginPage(jobs: _jobs, session: _session);
          }
          return HomeShell(store: _store, jobs: _jobs, tick: _tick, session: _session);
        },
      ),
    );
  }
}

Dest _destAt(int index) {
  final entries = [for (final group in navGroups) ...group.entries];
  return entries[index].dest;
}

int _indexOf(Dest dest) {
  final entries = [for (final group in navGroups) ...group.entries];
  return entries.indexWhere((entry) => entry.dest == dest);
}

String _label(Dest dest) {
  if (dest == Dest.manager) return 'Database Manager';
  for (final group in navGroups) {
    for (final entry in group.entries) {
      if (entry.dest == dest) return entry.label;
    }
  }
  return 'EmTrack';
}

class HomeShell extends StatefulWidget {
  const HomeShell({
    super.key,
    required this.store,
    required this.jobs,
    required this.tick,
    required this.session,
  });

  final LookupStore store;
  final MigrationController jobs;
  final Listenable tick;
  final AppSession session;

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = _indexOf(Dest.manager);

  void _open(Dest dest) => setState(() => _index = _indexOf(dest));

  Widget _page(Dest dest) {
    return switch (dest) {
      Dest.plant => PlantPage(jobs: widget.jobs, session: widget.session),
      Dest.images => const ImagesPage(),
      Dest.overview => OverviewPage(store: widget.store, onOpen: _open),
      Dest.manager => ManagerPage(store: widget.store, jobs: widget.jobs),
      Dest.tables => TablesPage(jobs: widget.jobs),
      Dest.mappers => LookupsPage(store: widget.store, jobs: widget.jobs, bundleId: 'mappers'),
      Dest.sourceValues => LookupsPage(store: widget.store, jobs: widget.jobs, bundleId: 'values'),
      Dest.azureValues => LookupsPage(store: widget.store, jobs: widget.jobs, bundleId: 'azure'),
      Dest.newValues => LookupsPage(store: widget.store, jobs: widget.jobs, bundleId: 'new'),
      Dest.collect => CollectPage(jobs: widget.jobs),
      Dest.maps => MapsPage(store: widget.store),
      Dest.addAzure => AzureAddPage(store: widget.store),
      Dest.merger => MergerPage(jobs: widget.jobs),
      Dest.pipeline => PipelinePage(store: widget.store, onOpen: _open),
      Dest.workspace => const WorkspacePage(),
      Dest.activity => ActivityPage(jobs: widget.jobs),
    };
  }

  List<NavEntry> _chips(Dest dest) {
    return switch (dest) {
      Dest.manager => const [],
      Dest.plant || Dest.images => navGroups[0].entries,
      Dest.mappers || Dest.sourceValues || Dest.azureValues || Dest.newValues => navGroups[2].entries,
      Dest.collect || Dest.maps || Dest.addAzure || Dest.merger || Dest.pipeline => navGroups[3].entries,
      _ => [
        for (final entry in navGroups[1].entries)
          if (entry.dest != Dest.manager) entry,
        ...navGroups[4].entries,
      ],
    };
  }

  @override
  Widget build(BuildContext context) {
    final dest = _destAt(_index);
    final page = ListenableBuilder(listenable: widget.tick, builder: (context, _) => _page(dest));
    final wide = MediaQuery.sizeOf(context).width >= 960;
    if (wide) {
      return Scaffold(
        body: Row(
          children: [
            SizedBox(
              width: 272,
              child: _Rail(dest: dest, session: widget.session, onOpen: _open, onSignOut: widget.session.signOut),
            ),
            const VerticalDivider(width: 1),
            Expanded(child: page),
          ],
        ),
      );
    }
    return Scaffold(
      drawer: Drawer(
        backgroundColor: Colors.white,
        child: Builder(
          builder: (drawerContext) => _Rail(
            dest: dest,
            session: widget.session,
            onOpen: (next) {
              _open(next);
              Navigator.pop(drawerContext);
            },
            onSignOut: () {
              Navigator.pop(drawerContext);
              widget.session.signOut();
            },
          ),
        ),
      ),
      appBar: AppBar(
        title: Row(
          children: [
            const DecoratedBox(
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.all(Radius.circular(4))),
              child: Padding(
                padding: EdgeInsets.all(4),
                child: Image(image: AssetImage(asmgiLogo), height: 22, fit: BoxFit.contain),
              ),
            ),
            const SizedBox(width: 10),
            Flexible(child: Text(_label(dest), overflow: TextOverflow.ellipsis)),
          ],
        ),
        actions: [
          IconButton(tooltip: 'Sign out', onPressed: widget.session.signOut, icon: const Icon(Icons.logout)),
        ],
        bottom: const PreferredSize(
          preferredSize: Size.fromHeight(1),
          child: Divider(height: 1, thickness: 1, color: Color(0xFFE6E6E6)),
        ),
      ),
      body: Column(
        children: [
          if (_chips(dest).length > 1) _SectionChips(entries: _chips(dest), selected: dest, onOpen: _open),
          Expanded(child: page),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _barIndex(dest),
        height: 68,
        backgroundColor: Colors.white,
        indicatorColor: const Color(0xFFE5F3EB),
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
        destinations: const [
          NavigationDestination(icon: Icon(Icons.storage_outlined), selectedIcon: Icon(Icons.storage), label: 'Home'),
          NavigationDestination(icon: Icon(Icons.factory_outlined), selectedIcon: Icon(Icons.factory), label: 'Plant'),
          NavigationDestination(icon: Icon(Icons.compare_arrows), label: 'Lookups'),
          NavigationDestination(icon: Icon(Icons.route_outlined), selectedIcon: Icon(Icons.route), label: 'Pipeline'),
          NavigationDestination(icon: Icon(Icons.grid_view_outlined), selectedIcon: Icon(Icons.grid_view), label: 'More'),
        ],
        onDestinationSelected: (index) => _open(const [
          Dest.manager,
          Dest.plant,
          Dest.mappers,
          Dest.collect,
          Dest.overview,
        ][index]),
      ),
    );
  }
}

int _barIndex(Dest dest) {
  return switch (dest) {
    Dest.manager => 0,
    Dest.plant || Dest.images => 1,
    Dest.mappers || Dest.sourceValues || Dest.azureValues || Dest.newValues => 2,
    Dest.collect || Dest.maps || Dest.addAzure || Dest.merger || Dest.pipeline => 3,
    _ => 4,
  };
}

class _SectionChips extends StatelessWidget {
  const _SectionChips({required this.entries, required this.selected, required this.onOpen});

  final List<NavEntry> entries;
  final Dest selected;
  final ValueChanged<Dest> onOpen;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 48,
      child: ListView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
        children: [
          for (final entry in entries)
            Padding(
              padding: const EdgeInsets.only(right: 8),
              child: ChoiceChip(
                label: Text(entry.label, style: const TextStyle(color: Colors.black)),
                selected: entry.dest == selected,
                selectedColor: const Color(0xFFE5F3EB),
                backgroundColor: Colors.white,
                side: const BorderSide(color: Color(0xFFD5E2DB)),
                onSelected: (_) => onOpen(entry.dest),
              ),
            ),
        ],
      ),
    );
  }
}

class _Rail extends StatelessWidget {
  const _Rail({required this.dest, required this.session, required this.onOpen, required this.onSignOut});

  final Dest dest;
  final AppSession session;
  final ValueChanged<Dest> onOpen;
  final VoidCallback onSignOut;

  @override
  Widget build(BuildContext context) {
    final name = session.current?.name ?? 'Signed in';
    return Material(
      color: Colors.white,
      child: SafeArea(
        child: Column(
          children: [
            const Padding(
              padding: EdgeInsets.fromLTRB(16, 16, 16, 8),
              child: Row(
                children: [
                  DecoratedBox(
                    decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.all(Radius.circular(4))),
                    child: Padding(
                      padding: EdgeInsets.all(4),
                      child: Image(image: AssetImage(asmgiLogo), height: 22, fit: BoxFit.contain),
                    ),
                  ),
                  SizedBox(width: 10),
                  Text('EmTrack', style: TextStyle(color: Colors.black, fontSize: 18, fontWeight: FontWeight.w700)),
                ],
              ),
            ),
            Expanded(
              child: ListView(
                children: [
                  for (final group in navGroups) ...[
                    Padding(
                      padding: const EdgeInsets.fromLTRB(18, 16, 16, 6),
                      child: Text(group.title.toUpperCase(), style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFF1F7A4D), letterSpacing: 0.6)),
                    ),
                    for (final entry in group.entries)
                      ListTile(
                        dense: true,
                        selected: entry.dest == dest,
                        selectedTileColor: const Color(0xFFE5F3EB),
                        leading: Icon(entry.icon, size: 20, color: Colors.black),
                        title: Text(entry.label, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                        onTap: () => onOpen(entry.dest),
                      ),
                  ],
                ],
              ),
            ),
            const Divider(height: 1),
            ListTile(
              leading: const Icon(Icons.person, color: Colors.black),
              title: Text(name, maxLines: 1, overflow: TextOverflow.ellipsis),
              subtitle: const Text('Sign out'),
              onTap: onSignOut,
            ),
          ],
        ),
      ),
    );
  }
}
