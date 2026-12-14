import 'package:flutter/material.dart';

import '../app_session.dart';
import '../migration_controller.dart';
import '../plant_images.dart';

class LoginPage extends StatefulWidget {
  const LoginPage({super.key, required this.jobs, required this.session});

  final MigrationController jobs;
  final AppSession session;

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _name = TextEditingController();
  final _password = TextEditingController();

  @override
  void dispose() {
    _name.dispose();
    _password.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final waiting = widget.jobs.busy && widget.jobs.mdbTables.isEmpty;
    final missing = !waiting && widget.jobs.mdbTables.isEmpty;
    return Scaffold(
      backgroundColor: const Color(0xFFF3F6F4),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(20, 28, 20, 24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Column(
                children: [
                  const DecoratedBox(
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.all(Radius.circular(12)),
                    ),
                    child: Padding(
                      padding: EdgeInsets.symmetric(horizontal: 18, vertical: 12),
                      child: Image(image: AssetImage(asmgiLogo), height: 42, fit: BoxFit.contain),
                    ),
                  ),
                  const SizedBox(height: 16),
                  const Text('EmTrack', style: TextStyle(color: Color(0xFF163026), fontSize: 32, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 4),
                  const Text('Plant sign-in', style: TextStyle(color: Color(0xFF1F7A4D), fontWeight: FontWeight.w700)),
                  const SizedBox(height: 20),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(22, 24, 22, 22),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          const Text('Welcome back', style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700)),
                          const SizedBox(height: 6),
                          const Text(
                            'Use a name and password from the plant USERS table.',
                            style: TextStyle(height: 1.35),
                          ),
                          const SizedBox(height: 18),
                          TextField(
                            controller: _name,
                            textInputAction: TextInputAction.next,
                            decoration: const InputDecoration(
                              labelText: 'User name',
                              prefixIcon: Icon(Icons.person_outline),
                            ),
                          ),
                          const SizedBox(height: 12),
                          TextField(
                            controller: _password,
                            obscureText: true,
                            onSubmitted: (_) => _submit(),
                            decoration: const InputDecoration(
                              labelText: 'Password',
                              prefixIcon: Icon(Icons.lock_outline),
                            ),
                          ),
                          const SizedBox(height: 16),
                          if (waiting) const Text('Opening the plant users...'),
                          if (missing)
                            const Text(
                              'The plant USERS table is not on this phone yet, so sign-in cannot check a password.',
                              style: TextStyle(height: 1.35),
                            ),
                          if (widget.session.message != null)
                            Text(widget.session.message!, style: const TextStyle(color: Color(0xFF8C3A32))),
                          const SizedBox(height: 12),
                          FilledButton(
                            onPressed: waiting || missing || widget.session.checking ? null : _submit,
                            child: Text(widget.session.checking ? 'Checking...' : 'Sign in'),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _submit() async {
    await widget.session.signIn(widget.jobs, _name.text, _password.text);
  }
}
