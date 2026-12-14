import 'package:flutter/material.dart';

import '../migration_controller.dart';
import '../plant_images.dart';

class SplashPage extends StatefulWidget {
  const SplashPage({super.key, required this.jobs, required this.onDone});

  final MigrationController jobs;
  final VoidCallback onDone;

  @override
  State<SplashPage> createState() => _SplashPageState();
}

class _SplashPageState extends State<SplashPage> {
  @override
  void initState() {
    super.initState();
    Future.delayed(const Duration(milliseconds: 1700), () {
      if (mounted) widget.onDone();
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF3F6F4),
      body: SafeArea(
        child: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const DecoratedBox(
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.all(Radius.circular(12)),
                  boxShadow: [BoxShadow(color: Color(0x33000000), blurRadius: 12, offset: Offset(0, 4))],
                ),
                child: Padding(
                  padding: EdgeInsets.symmetric(horizontal: 22, vertical: 16),
                  child: Image(image: AssetImage(asmgiLogo), height: 64, fit: BoxFit.contain),
                ),
              ),
              const SizedBox(height: 20),
              const Text('EmTrack', style: TextStyle(fontSize: 28, fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              Text(widget.jobs.status, style: const TextStyle(color: Color(0xFF1F7A4D), fontWeight: FontWeight.w700)),
              const SizedBox(height: 22),
              const SizedBox(
                width: 180,
                child: LinearProgressIndicator(color: Color(0xFF1F7A4D), backgroundColor: Color(0xFFD7E8DE)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
