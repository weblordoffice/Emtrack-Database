class PlantForm {
  const PlantForm({
    required this.code,
    required this.title,
    required this.group,
    required this.detail,
    this.tables = const [],
    this.kind = PlantKind.data,
  });

  final String code;
  final String title;
  final String group;
  final String detail;
  final List<String> tables;
  final PlantKind kind;
}

enum PlantKind { data, dashboard, about, mail, signedIn, adjust, graph }

const plantForms = <PlantForm>[
  PlantForm(code: 'frmMain', title: 'Main', group: 'Main', kind: PlantKind.dashboard, detail: 'Plant home with the live counts from this database.'),
  PlantForm(code: 'frmAccount', title: 'Account', group: 'Accounts', tables: ['ACCOUNTS', 'ParentAccount', 'AcctFilter', 'Dealer'], detail: 'Mine account, parent account, and dealer.'),
  PlantForm(code: 'frmSetFilter', title: 'Account filter', group: 'Accounts', tables: ['AcctFilter'], detail: 'Which account the screens are filtered to.'),
  PlantForm(code: 'frmUserAdmin', title: 'User admin', group: 'Accounts', tables: ['USERS'], detail: 'Plant users. Passwords stay hidden.'),
  PlantForm(code: 'frmLogin', title: 'Login', group: 'Accounts', kind: PlantKind.signedIn, detail: 'frmLogin. The sign-in screen that opens the plant.'),
  PlantForm(code: 'frmAdjLogin', title: 'Adjustment login', group: 'Accounts', kind: PlantKind.adjust, tables: ['Adjustment'], detail: 'frmAdjLogin asks for the password again before adjustments.'),
  PlantForm(code: 'frmVehicle', title: 'Vehicles', group: 'Vehicles', tables: ['VEHICLES', 'VEHDEF', 'VEHMAN', 'VEHTYPE', 'VEHLOC'], detail: 'Units, models, manufacturers, and types.'),
  PlantForm(code: 'ucInfoVeh', title: 'Vehicle info', group: 'Vehicles', tables: ['VEHICLES', 'VEHDEF'], detail: 'The vehicle information panel.'),
  PlantForm(code: 'ucMeterChg', title: 'Meter change', group: 'Vehicles', tables: ['VehHours', 'VehHoursLog'], detail: 'Hour and distance readings.'),
  PlantForm(code: 'frmRepVehImg', title: 'Vehicle image report', group: 'Vehicles', tables: ['VEHICLES', 'PICDEF'], detail: 'Vehicle list with picture definitions.'),
  PlantForm(code: 'ucInvTire', title: 'Tire inventory', group: 'Inventory', tables: ['Tires', 'TIRESIZE', 'TIRETYPE', 'TIREMAN', 'TIREGROUP'], detail: 'Tires in stock and their size, type, and make.'),
  PlantForm(code: 'ucInvRim', title: 'Rim inventory', group: 'Inventory', tables: ['Rims', 'RimSize', 'RimType', 'RimMan', 'RimValve'], detail: 'Rims in stock and their size, type, and make.'),
  PlantForm(code: 'ucInvTread', title: 'Tread inventory', group: 'Inventory', tables: ['TREADS', 'TreadType', 'TreadDepth', 'X-Treads'], detail: 'Treads, depth, and extra tread records.'),
  PlantForm(code: 'ucInvOptn', title: 'Inventory options', group: 'Inventory', tables: ['TIRESIZE', 'RimSize', 'TreadType', 'COMPOUND', 'PLYCODE', 'INDCODE'], detail: 'Lookup options used while adding inventory.'),
  PlantForm(code: 'frmInventory', title: 'Inventory', group: 'Inventory', tables: ['Tires', 'Rims', 'TREADS', 'Casings'], detail: 'Combined tire, rim, tread, and casing stock.'),
  PlantForm(code: 'ucMounting', title: 'Mounting', group: 'Inventory', tables: ['Tires', 'VEHICLES', 'Rims'], detail: 'Tires and rims that can be mounted on a vehicle.'),
  PlantForm(code: 'frmAddCsgRim', title: 'Add casing or rim', group: 'Inventory', tables: ['Casings', 'CARCASS', 'CasingType', 'Rims'], detail: 'Casings and rims added into inventory.'),
  PlantForm(code: 'frmInspect', title: 'Inspect', group: 'Inspection', tables: ['TIREHIST', 'WEARCOND', 'CasingCond'], detail: 'Inspection history with wear and casing conditions.'),
  PlantForm(code: 'ucInspTire', title: 'Inspect tire', group: 'Inspection', tables: ['TIREHIST', 'WEARCOND', 'CasingCond', 'TreadDepth'], detail: 'Tire inspection entry.'),
  PlantForm(code: 'ucInspRim', title: 'Inspect rim', group: 'Inspection', tables: ['RimHist', 'RimCond'], detail: 'Rim inspection entry.'),
  PlantForm(code: 'frmInspAll', title: 'Inspect all', group: 'Inspection', tables: ['TIREHIST', 'RimHist'], detail: 'Tire and rim inspection history together.'),
  PlantForm(code: 'InspInfo', title: 'Inspection info', group: 'Inspection', tables: ['TIREHIST', 'WEARCOND', 'CasingCond'], detail: 'Inspection detail panel.'),
  PlantForm(code: 'ucRmvTire', title: 'Remove tire', group: 'Removal', tables: ['RMVCODE', 'TIREHIST'], detail: 'Removal reasons and tire history.'),
  PlantForm(code: 'ucRmvRim', title: 'Remove rim', group: 'Removal', tables: ['RimRmv', 'RimCond'], detail: 'Rim removal records.'),
  PlantForm(code: 'frmDismount', title: 'Dismount', group: 'Removal', tables: ['TIREHIST', 'RMVCODE'], detail: 'Dismount history.'),
  PlantForm(code: 'frmRepRemove', title: 'Removal report', group: 'Removal', tables: ['RMVCODE', 'RimRmv'], detail: 'Removal codes for tires and rims.'),
  PlantForm(code: 'frmRepScrap', title: 'Scrap report', group: 'Removal', tables: ['RMVCODE', 'TIREHIST'], detail: 'Scrap and removal history.'),
  PlantForm(code: 'frmRepScrapTD', title: 'Scrap tread report', group: 'Removal', tables: ['TreadDepth', 'RMVCODE'], detail: 'Tread depth against removal reasons.'),
  PlantForm(code: 'frmTireHistory', title: 'Tire history', group: 'History', tables: ['TIREHIST'], detail: 'Full tire history.'),
  PlantForm(code: 'frmHistDetail', title: 'History detail', group: 'History', tables: ['TIREHIST'], detail: 'One history record, shown with the full history table.'),
  PlantForm(code: 'ucInfoTire', title: 'Tire info', group: 'History', tables: ['Tires', 'TIREHIST'], detail: 'Tire record and its history.'),
  PlantForm(code: 'ucInfoRim', title: 'Rim info', group: 'History', tables: ['Rims', 'RimHist'], detail: 'Rim record and its history.'),
  PlantForm(code: 'ucInfoInstall', title: 'Install info', group: 'History', tables: ['TIREHIST', 'VEHICLES'], detail: 'Where a tire was installed.'),
  PlantForm(code: 'ucInfoRotate', title: 'Rotation info', group: 'History', tables: ['TIREHIST'], detail: 'Rotation history.'),
  PlantForm(code: 'frmTransfer', title: 'Transfer', group: 'History', tables: ['TIREHIST', 'VEHICLES'], detail: 'Transfers recorded in tire history.'),
  PlantForm(code: 'frmEntry', title: 'Data entry', group: 'History', tables: ['TIREHIST'], detail: 'The main history entry screen.'),
  PlantForm(code: 'frmAdjustment', title: 'Adjustments', group: 'History', kind: PlantKind.adjust, tables: ['Adjustment'], detail: 'Adjustment records. Asks for the password again.'),
  PlantForm(code: 'frmPalm', title: 'Palm sync', group: 'History', tables: ['PalmSyncCtrl', 'PalmSyncParam', 'PalmSyncXref'], detail: 'Handheld sync control, parameters, and cross reference.'),
  PlantForm(code: 'frmReport', title: 'Reports', group: 'Reports', tables: ['TIREHIST', 'VehHours'], detail: 'Report menu data: history and meter readings.'),
  PlantForm(code: 'frmRepExport', title: 'Export report', group: 'Reports', tables: ['TIREHIST'], detail: 'History rows used by the export report.'),
  PlantForm(code: 'frmRepForecast', title: 'Forecast report', group: 'Reports', tables: ['Tires', 'TreadDepth'], detail: 'Stock and tread depth used for the forecast.'),
  PlantForm(code: 'frmRepNeeds', title: 'Needs report', group: 'Reports', tables: ['Tires', 'VEHICLES'], detail: 'Tires and vehicles for the needs report.'),
  PlantForm(code: 'frmRepRotation', title: 'Rotation report', group: 'Reports', tables: ['TIREHIST', 'VEHICLES'], detail: 'Rotation history by vehicle.'),
  PlantForm(code: 'frmRepTitle', title: 'Report title', group: 'Reports', tables: ['ACCOUNTS'], detail: 'Account name used as the report title.'),
  PlantForm(code: 'frmRepMatch', title: 'Match report', group: 'Reports', tables: ['Tires', 'TIRESIZE'], detail: 'Tires matched to sizes.'),
  PlantForm(code: 'frmRepFlip', title: 'Flip report', group: 'Reports', tables: ['TIREHIST'], detail: 'History rows for the flip report.'),
  PlantForm(code: 'frmRepCost', title: 'Cost report', group: 'Reports', tables: ['Tires', 'COMPOUND'], detail: 'Tires and compounds for the cost report.'),
  PlantForm(code: 'frmRepDataColl', title: 'Data collection report', group: 'Reports', tables: ['TIREHIST', 'VehHours'], detail: 'Collected history and meter readings.'),
  PlantForm(code: 'frmRepFleetSvy', title: 'Fleet survey', group: 'Reports', tables: ['VEHICLES', 'Tires', 'Rims'], detail: 'Fleet survey of vehicles, tires, and rims.'),
  PlantForm(code: 'frmGraph', title: 'Graph', group: 'Reports', kind: PlantKind.graph, detail: 'Row counts behind the plant graphs.'),
  PlantForm(code: 'frmRepInflation', title: 'Inflation report', group: 'Reports', tables: ['TIREHIST'], detail: 'History rows used for inflation.'),
  PlantForm(code: 'frmRepDailySum', title: 'Daily summary', group: 'Reports', tables: ['TIREHIST', 'VehHours'], detail: 'Daily history and hours.'),
  PlantForm(code: 'frmRepRimInsp', title: 'Rim inspection report', group: 'Reports', tables: ['RimHist', 'RimCond'], detail: 'Rim inspections and conditions.'),
  PlantForm(code: 'frmTabMan', title: 'Table manager', group: 'Setup', tables: ['COMPOUND', 'TIRESIZE', 'TIRETYPE', 'RimSize', 'VEHMAN', 'TableTranslation'], detail: 'Lookup tables the plant maintains.'),
  PlantForm(code: 'frmColorTable', title: 'Color table', group: 'Setup', tables: ['ColorTable'], detail: 'Colors used on the plant screens.'),
  PlantForm(code: 'frmSendMail', title: 'Send mail', group: 'Setup', kind: PlantKind.mail, detail: 'frmSendMail. This database has no saved mail.'),
  PlantForm(code: 'frmShowError', title: 'Errors', group: 'Setup', tables: ['ActionLog'], detail: 'Action log for errors raised by the plant.'),
  PlantForm(code: 'frmAbout', title: 'About', group: 'Setup', kind: PlantKind.about, detail: 'About this EmTrack plant database.'),
];

List<String> get plantGroups {
  final seen = <String>[];
  for (final form in plantForms) {
    if (!seen.contains(form.group)) seen.add(form.group);
  }
  return seen;
}
