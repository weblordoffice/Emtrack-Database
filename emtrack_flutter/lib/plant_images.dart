class NamedImage {
  const NamedImage(this.label, this.asset);

  final String label;
  final String asset;
}

class TireSheet {
  const TireSheet(this.sheet, this.assets);

  final String sheet;
  final List<String> assets;
}

class VehiclePicture {
  const VehiclePicture({
    required this.picId,
    required this.code,
    required this.palm,
    required this.axles,
    required this.tires,
  });

  final int picId;
  final String code;
  final String palm;
  final int axles;
  final int tires;
}

const asmgiLogo = 'assets/images/logo_11.jpg';
const goodyearLogo = 'assets/images/logo_13.jpg';

const plantLogos = <NamedImage>[
  NamedImage('ASMGi', 'assets/images/logo_11.jpg'),
  NamedImage('Goodyear', 'assets/images/logo_13.jpg'),
  NamedImage('MACA', 'assets/images/logo_14.jpg'),
  NamedImage('Purcell', 'assets/images/logo_15.jpg'),
  NamedImage('Banghong', 'assets/images/logo_16.jpg'),
  NamedImage('Fountain Tire', 'assets/images/logo_19.jpg'),
  NamedImage('GTS', 'assets/images/logo_20.jpg'),
];

const tireSheets = <TireSheet>[
  TireSheet('ADVANCE TYRE-118', ['assets/images/tires/image1.png']),
  TireSheet('AEOLUS-73', ['assets/images/tires/image2.jpeg']),
  TireSheet('ALTURA-CEAT-78', ['assets/images/tires/image3.png', 'assets/images/tires/image4.jpeg']),
  TireSheet('BELSHINA-47', ['assets/images/tires/image5.jpeg']),
  TireSheet('BKT-108', ['assets/images/tires/image6.jpeg']),
  TireSheet('BOTO-25', ['assets/images/tires/image7.gif']),
  TireSheet('BRIDGESTONE-271', ['assets/images/tires/image8.jpeg']),
  TireSheet('COBA-32', ['assets/images/tires/image9.png']),
  TireSheet('CONTINENTAL-54', ['assets/images/tires/image10.png']),
  TireSheet('DEESTONE-17', ['assets/images/tires/image11.gif']),
  TireSheet('DOUBLE COIN-51', ['assets/images/tires/image12.png']),
  TireSheet('DURATREAD-66', ['assets/images/tires/image13.jpeg']),
  TireSheet('DYNAMAXX-10', ['assets/images/tires/image14.png']),
  TireSheet('ECOMEGA-12', ['assets/images/tires/image15.png']),
  TireSheet('EUROTIRE-23', ['assets/images/tires/image16.jpeg']),
  TireSheet('FIRESTONE-119', ['assets/images/tires/image17.gif']),
  TireSheet('GALAXY PRIMEX-63', ['assets/images/tires/image18.png']),
  TireSheet('GOODRIDE-131', ['assets/images/tires/image19.jpeg']),
  TireSheet('GOODYEAR-548', ['assets/images/tires/image20.jpeg']),
  TireSheet('HILO-65', ['assets/images/tires/image21.jpeg']),
  TireSheet('LINGLONG-79', ['assets/images/tires/image22.png']),
  TireSheet('MAGNA-125', ['assets/images/tires/image23.png']),
  TireSheet('MARCHER-137', ['assets/images/tires/image24.png']),
  TireSheet('MARRIS-59', ['assets/images/tires/image25.png']),
  TireSheet('MAXAM-57', ['assets/images/tires/image26.png']),
  TireSheet('MICHELIN-209', ['assets/images/tires/image27.jpeg']),
  TireSheet('MITAS-62', ['assets/images/tires/image28.jpeg']),
  TireSheet('PETLAS-22', ['assets/images/tires/image29.jpeg']),
  TireSheet('TECHKING-143', ['assets/images/tires/image30.png']),
  TireSheet('TIANLI-5', ['assets/images/tires/image31.png']),
  TireSheet('TITAN-179', ['assets/images/tires/image32.jpeg']),
  TireSheet('TOYO-124', ['assets/images/tires/image33.jpeg']),
  TireSheet('TRIANGLE-22', ['assets/images/tires/image34.jpeg']),
];

const vehiclePictures = <VehiclePicture>[
  VehiclePicture(picId: 1, code: '22', palm: 'A', axles: 2, tires: 4),
  VehiclePicture(picId: 2, code: '24', palm: 'B', axles: 2, tires: 6),
  VehiclePicture(picId: 3, code: '222', palm: 'C', axles: 3, tires: 6),
  VehiclePicture(picId: 4, code: '244', palm: 'D', axles: 3, tires: 10),
  VehiclePicture(picId: 5, code: '44', palm: 'E', axles: 2, tires: 8),
  VehiclePicture(picId: 6, code: '2244', palm: 'F', axles: 4, tires: 12),
  VehiclePicture(picId: 7, code: '2222', palm: 'G', axles: 4, tires: 8),
  VehiclePicture(picId: 8, code: '22222', palm: 'H', axles: 5, tires: 10),
  VehiclePicture(picId: 9, code: '42', palm: 'I', axles: 2, tires: 6),
  VehiclePicture(picId: 10, code: '444', palm: 'J', axles: 3, tires: 12),
  VehiclePicture(picId: 11, code: '222222', palm: 'K', axles: 6, tires: 12),
  VehiclePicture(picId: 12, code: '2222222', palm: 'L', axles: 7, tires: 14),
  VehiclePicture(picId: 13, code: '22222222', palm: 'M', axles: 8, tires: 16),
  VehiclePicture(picId: 14, code: '222222222', palm: 'N', axles: 9, tires: 18),
  VehiclePicture(picId: 15, code: '44444', palm: 'O', axles: 5, tires: 20),
  VehiclePicture(picId: 16, code: '2', palm: '', axles: 1, tires: 2),
  VehiclePicture(picId: 17, code: '4', palm: '', axles: 1, tires: 4),
  VehiclePicture(picId: 18, code: '4442', palm: '', axles: 4, tires: 14),
  VehiclePicture(picId: 19, code: '4422', palm: '', axles: 4, tires: 12),
  VehiclePicture(picId: 20, code: '442', palm: '', axles: 3, tires: 10),
  VehiclePicture(picId: 21, code: '2444', palm: '', axles: 4, tires: 14),
];

int get tireImageCount => tireSheets.fold(0, (sum, sheet) => sum + sheet.assets.length);
