import 'package:flutter/material.dart' show TimeOfDay;
import 'package:shared_preferences/shared_preferences.dart';

import '../ble/packets.dart';
import 'app_settings.dart';

/// Where [AppSettings] and each foot's remembered insole live. The app uses
/// [PrefsSettingsStore] (Android `SharedPreferences`, in the app's private
/// `shared_prefs/` folder, not the database), so clearing the test data
/// (`lib/storage/test_data.dart`) never resets them. Tests use
/// [MemorySettingsStore].
abstract interface class SettingsStore {
  AppSettings load();
  Future<void> save(AppSettings settings);

  /// The insole bound to [side] (its BLE device id), remembered so the app
  /// reconnects it at start (user decision 2A, S8B). Null = none.
  String? boundInsole(FootSide side);
  Future<void> setBoundInsole(FootSide side, String? deviceId);

  /// The calibration `device_id` of the board bound to [side] (S10b,
  /// BACKLOG 80): with [boundInsole], the board's identity. Null = not
  /// known yet (recorded at its next connect).
  String? boundBoardId(FootSide side);
  Future<void> setBoundBoardId(FootSide side, String? calibrationId);

  /// The patient's "ยกเลิกการเชื่อมต่อ" for [side]: the app does not
  /// reconnect at start, but the board stays bound (S10b decision 5a).
  bool insolePaused(FootSide side);
  Future<void> setInsolePaused(FootSide side, bool paused);

  /// Whether the app has shown the Android 13+ notification prompt from the
  /// "ตรวจเท้า" tab once (S8C, user decision 3): it is not shown again from
  /// there; Settings can still ask.
  bool get notificationPromptShown;
  Future<void> setNotificationPromptShown();

  /// Whether the app has asked for notifications the first time both
  /// insoles streamed (S9, user decision 2026-11-02, BACKLOG 73): asked
  /// once, apart from the "ตรวจเท้า" ask above.
  bool get connectPromptShown;
  Future<void> setConnectPromptShown();
}

/// Preference keys. Never rename one: a renamed key silently resets that
/// setting on the phone.
abstract final class SettingsKeys {
  static const name = 'settings.name';
  static const textSize = 'settings.textSize';
  static const sound = 'settings.sound';
  static const footCheckReminder = 'settings.footCheckReminder';
  static const reminderMinute = 'settings.reminderMinuteOfDay';
  static String boundInsole(FootSide side) => 'insole.bound.${side.name}';
  static String boundBoardId(FootSide side) => 'insole.boardId.${side.name}';
  static String insolePaused(FootSide side) => 'insole.paused.${side.name}';
  static const notificationPromptShown = 'notify.promptShown';
  static const connectPromptShown = 'notify.connectPromptShown';
}

class PrefsSettingsStore implements SettingsStore {
  PrefsSettingsStore(this._prefs);

  final SharedPreferences _prefs;

  static Future<PrefsSettingsStore> open() async =>
      PrefsSettingsStore(await SharedPreferences.getInstance());

  @override
  AppSettings load() {
    const d = AppSettings();
    final size = _prefs.getString(SettingsKeys.textSize);
    final minute = _prefs.getInt(SettingsKeys.reminderMinute);
    return AppSettings(
      name: _prefs.getString(SettingsKeys.name),
      textSize: TextSizeOption.values.asNameMap()[size] ?? d.textSize,
      sound: _prefs.getBool(SettingsKeys.sound) ?? d.sound,
      footCheckReminder:
          _prefs.getBool(SettingsKeys.footCheckReminder) ?? d.footCheckReminder,
      reminderTime: minute == null || minute < 0 || minute >= 24 * 60
          ? d.reminderTime
          : TimeOfDay(hour: minute ~/ 60, minute: minute % 60),
    );
  }

  @override
  Future<void> save(AppSettings s) async {
    final name = s.greetingName;
    await Future.wait([
      if (name == null)
        _prefs.remove(SettingsKeys.name)
      else
        _prefs.setString(SettingsKeys.name, name),
      _prefs.setString(SettingsKeys.textSize, s.textSize.name),
      _prefs.setBool(SettingsKeys.sound, s.sound),
      _prefs.setBool(SettingsKeys.footCheckReminder, s.footCheckReminder),
      _prefs.setInt(
        SettingsKeys.reminderMinute,
        s.reminderTime.hour * 60 + s.reminderTime.minute,
      ),
    ]);
  }

  @override
  String? boundInsole(FootSide side) =>
      _prefs.getString(SettingsKeys.boundInsole(side));

  @override
  Future<void> setBoundInsole(FootSide side, String? deviceId) async {
    final key = SettingsKeys.boundInsole(side);
    if (deviceId == null) {
      await _prefs.remove(key);
    } else {
      await _prefs.setString(key, deviceId);
    }
  }

  @override
  String? boundBoardId(FootSide side) =>
      _prefs.getString(SettingsKeys.boundBoardId(side));

  @override
  Future<void> setBoundBoardId(FootSide side, String? calibrationId) async {
    final key = SettingsKeys.boundBoardId(side);
    if (calibrationId == null) {
      await _prefs.remove(key);
    } else {
      await _prefs.setString(key, calibrationId);
    }
  }

  @override
  bool insolePaused(FootSide side) =>
      _prefs.getBool(SettingsKeys.insolePaused(side)) ?? false;

  @override
  Future<void> setInsolePaused(FootSide side, bool paused) =>
      _prefs.setBool(SettingsKeys.insolePaused(side), paused);

  @override
  bool get notificationPromptShown =>
      _prefs.getBool(SettingsKeys.notificationPromptShown) ?? false;

  @override
  Future<void> setNotificationPromptShown() =>
      _prefs.setBool(SettingsKeys.notificationPromptShown, true);

  @override
  bool get connectPromptShown =>
      _prefs.getBool(SettingsKeys.connectPromptShown) ?? false;

  @override
  Future<void> setConnectPromptShown() =>
      _prefs.setBool(SettingsKeys.connectPromptShown, true);
}

/// In memory only: tests, goldens and the emulator's fake-BLE runs.
class MemorySettingsStore implements SettingsStore {
  MemorySettingsStore({
    this.settings = const AppSettings(),
    Map<FootSide, String>? bound,
    Map<FootSide, String>? boardIds,
    this.notificationPromptShown = false,
    this.connectPromptShown = false,
  }) : _bound = {...?bound},
       _boardIds = {...?boardIds};

  /// What [load] returns; [save] replaces it.
  AppSettings settings;
  final Map<FootSide, String> _bound;
  final Map<FootSide, String> _boardIds;
  final _paused = <FootSide>{};

  @override
  AppSettings load() => settings;

  @override
  Future<void> save(AppSettings next) async => settings = next;

  @override
  String? boundInsole(FootSide side) => _bound[side];

  @override
  Future<void> setBoundInsole(FootSide side, String? deviceId) async {
    if (deviceId == null) {
      _bound.remove(side);
    } else {
      _bound[side] = deviceId;
    }
  }

  @override
  String? boundBoardId(FootSide side) => _boardIds[side];

  @override
  Future<void> setBoundBoardId(FootSide side, String? calibrationId) async {
    if (calibrationId == null) {
      _boardIds.remove(side);
    } else {
      _boardIds[side] = calibrationId;
    }
  }

  @override
  bool insolePaused(FootSide side) => _paused.contains(side);

  @override
  Future<void> setInsolePaused(FootSide side, bool paused) async =>
      paused ? _paused.add(side) : _paused.remove(side);

  @override
  bool notificationPromptShown;

  @override
  Future<void> setNotificationPromptShown() async =>
      notificationPromptShown = true;

  @override
  bool connectPromptShown;

  @override
  Future<void> setConnectPromptShown() async => connectPromptShown = true;
}
