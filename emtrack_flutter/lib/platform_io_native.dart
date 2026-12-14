import 'dart:io';

bool fileExistsSync(String path) => File(path).existsSync();

Future<String> readFileAsString(String path) => File(path).readAsString();

Future<void> writeFileAsString(String path, String contents) async {
  await File(path).writeAsString(contents);
}

int? fileLengthIfExistsSync(String path) {
  final file = File(path);
  return file.existsSync() ? file.lengthSync() : null;
}

int? countFilesInDirSync(String path) {
  final dir = Directory(path);
  if (!dir.existsSync()) return null;
  return dir.listSync().whereType<File>().length;
}

String pathBaseName(String path) {
  final parts = path.split(RegExp(r'[/\\]')).where((part) => part.isNotEmpty).toList();
  return parts.isEmpty ? path : parts.last;
}
