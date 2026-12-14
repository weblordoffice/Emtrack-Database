import 'package:flutter/material.dart';

import '../plant_images.dart';

class PlantLogoStrip extends StatelessWidget {
  const PlantLogoStrip({super.key});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 108,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: plantLogos.length,
        separatorBuilder: (_, _) => const SizedBox(width: 8),
        itemBuilder: (context, index) {
          final logo = plantLogos[index];
          return _ImageCard(label: logo.label, assets: [logo.asset], width: 150, height: 108);
        },
      ),
    );
  }
}

class TireBrandStrip extends StatelessWidget {
  const TireBrandStrip({super.key});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 132,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: tireSheets.length,
        separatorBuilder: (_, _) => const SizedBox(width: 8),
        itemBuilder: (context, index) {
          final sheet = tireSheets[index];
          return _ImageCard(label: sheet.sheet, assets: sheet.assets, width: 180, height: 132);
        },
      ),
    );
  }
}

class VehiclePictureStrip extends StatelessWidget {
  const VehiclePictureStrip({super.key});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 168,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: vehiclePictures.length,
        separatorBuilder: (_, _) => const SizedBox(width: 8),
        itemBuilder: (context, index) {
          final picture = vehiclePictures[index];
          return SizedBox(
            width: 120,
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(8),
                child: Column(
                  children: [
                    Expanded(child: AxleDiagram(code: picture.code)),
                    Text(picture.code, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
                    Text(
                      'Pic ${picture.picId}  ·  ${picture.tires} tires',
                      style: const TextStyle(fontSize: 11, color: Color(0xFF5C564C)),
                    ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

class AxleDiagram extends StatelessWidget {
  const AxleDiagram({super.key, required this.code});

  final String code;

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        for (final digit in code.split(''))
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 2),
            child: _axle(int.tryParse(digit) ?? 0),
          ),
      ],
    );
  }

  Widget _axle(int tires) {
    final left = tires ~/ 2;
    final right = tires - left;
    return Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        for (var i = 0; i < left; i++) const _TireMark(),
        Container(width: 18, height: 3, color: const Color(0xFF142033)),
        for (var i = 0; i < right; i++) const _TireMark(),
      ],
    );
  }
}

class _TireMark extends StatelessWidget {
  const _TireMark();

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 7,
      height: 12,
      margin: const EdgeInsets.symmetric(horizontal: 1),
      decoration: BoxDecoration(
        color: const Color(0xFF142033),
        borderRadius: BorderRadius.circular(2),
      ),
    );
  }
}

class _ImageCard extends StatelessWidget {
  const _ImageCard({
    required this.label,
    required this.assets,
    required this.width,
    required this.height,
  });

  final String label;
  final List<String> assets;
  final double width;
  final double height;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: width,
      height: height,
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Column(
            children: [
              Expanded(
                child: Row(
                  children: [
                    for (final asset in assets)
                      Expanded(child: Image.asset(asset, fit: BoxFit.contain)),
                  ],
                ),
              ),
              const SizedBox(height: 4),
              Text(label, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
            ],
          ),
        ),
      ),
    );
  }
}
