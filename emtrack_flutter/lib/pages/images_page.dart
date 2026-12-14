import 'package:flutter/material.dart';

import '../widgets/placed_images.dart';
import '../widgets/section.dart';

class ImagesPage extends StatelessWidget {
  const ImagesPage({super.key});

  @override
  Widget build(BuildContext context) {
    final pad = pagePadding(context);
    return PageFrame(
      title: 'Images',
      subtitle: 'Plant logos, tire sheets, and vehicle diagrams from the Access pictures.',
      child: ListView(
        padding: EdgeInsets.fromLTRB(pad, 0, pad, 16),
        children: const [
          Text('Logos', style: TextStyle(fontWeight: FontWeight.w700)),
          SizedBox(height: 8),
          PlantLogoStrip(),
          SizedBox(height: 16),
          Text('Tire sheets', style: TextStyle(fontWeight: FontWeight.w700)),
          SizedBox(height: 8),
          TireBrandStrip(),
          SizedBox(height: 16),
          Text('Vehicle pictures', style: TextStyle(fontWeight: FontWeight.w700)),
          SizedBox(height: 8),
          VehiclePictureStrip(),
        ],
      ),
    );
  }
}
