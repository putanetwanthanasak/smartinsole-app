import 'dart:async';
import 'dart:convert';

import 'package:fake_async/fake_async.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartinsole/ble/ble_central.dart';
import 'package:smartinsole/ble/ble_data_source.dart';
import 'package:smartinsole/ble/ble_event_log.dart';
import 'package:smartinsole/ble/ble_hub.dart';
import 'package:smartinsole/ble/foot_connector.dart';
import 'package:smartinsole/ble/foot_finder.dart';
import 'package:smartinsole/ble/link_state.dart';
import 'package:smartinsole/ble/ble_protocol.dart';
import 'package:smartinsole/ble/packets.dart';

import 'fake_ble_central.dart';
import 'packet_builder.dart';

/// Both feet's finders against a [FakeBleCentral], under fake time.
class FinderRig {
  FinderRig(
    this.async, {
    List<FakeInsole> insoles = const [],
    this.bound = const {},
    Map<FootSide, String> boardIds = const {},
  }) : central = FakeBleCentral(insoles: insoles) {
    this.boardIds = {...boardIds};
    final clock = async.getClock(DateTime(2026, 10, 25, 9));
    now = clock.now;
    log = BleEventLog(now: now, capacity: 1000);
    hub = BleHub(
      central: central,
      permissions: FakePermissions(),
      now: now,
      log: log,
    );
    remembered = {...bound};
    for (final side in FootSide.values) {
      sources[side] = BleDataSource(side: side, hub: hub, now: now);
      finders[side] = FootFinder(
        source: sources[side]!,
        hub: hub,
        now: now,
        recall: () => remembered[side],
        remember: (id) async {
          if (id == null) {
            remembered.remove(side);
          } else {
            remembered[side] = id;
          }
        },
        recallBoard: () => this.boardIds[side],
        rememberBoard: (id) async {
          if (id == null) {
            this.boardIds.remove(side);
          } else {
            this.boardIds[side] = id;
          }
        },
        paused: () => paused.contains(side),
        setPaused: (p) async => p ? paused.add(side) : paused.remove(side),
      );
    }
    settle();
  }

  final FakeAsync async;
  final FakeBleCentral central;
  final Map<FootSide, String> bound;
  late final Map<FootSide, String> remembered;
  late final Map<FootSide, String> boardIds;
  final paused = <FootSide>{};
  late final DateTime Function() now;
  late final BleEventLog log;
  late final BleHub hub;
  final sources = <FootSide, BleDataSource>{};
  final finders = <FootSide, FootFinder>{};

  FootFinder get left => finders[FootSide.left]!;
  FootFinder get right => finders[FootSide.right]!;
  BleDataSource get leftSource => sources[FootSide.left]!;
  BleDataSource get rightSource => sources[FootSide.right]!;

  void settle([Duration d = Duration.zero]) {
    async.elapse(d);
    async.flushMicrotasks();
  }

  /// Every call on [id]'s links, without the id prefix.
  List<String> callsOn(String id) => [
    for (final c in central.calls)
      if (c.startsWith('$id ')) c.substring(id.length + 1),
  ];

  List<String> logLines() => [for (final e in log.entries) e.message];
}

FakeInsole leftBoard({String id = 'L1', int mtu = 247, String? calId}) =>
    FakeInsole(
      id: id,
      name: 'SMARTINSOLE-L',
      footSide: 0,
      mtu: mtu,
      calibrationJson: calId == null
          ? null
          : jsonEncode({
              ...calibrationBlob(SensorLayout.fsrCount),
              'device_id': calId,
            }),
    );

FakeInsole rightBoard({String id = 'R1'}) =>
    FakeInsole(id: id, name: 'SMARTINSOLE-R', footSide: 1);

const startWrite = 'write control 01';

void main() {
  test('both insoles on: each foot finds its own and remembers it', () {
    fakeAsync((async) {
      // The right board first in the list, so the left foot meets it first.
      final rig = FinderRig(async, insoles: [rightBoard(), leftBoard()]);
      rig.left.find();
      rig.right.find();
      rig.settle(const Duration(seconds: 3));

      expect(rig.leftSource.state, isA<LinkStreaming>());
      expect(rig.leftSource.state.deviceId, 'L1');
      expect(rig.rightSource.state, isA<LinkStreaming>());
      expect(rig.rightSource.state.deviceId, 'R1');
      expect(rig.left.state, isA<FinderIdle>());
      expect(rig.right.state, isA<FinderIdle>());
      expect(rig.remembered, {FootSide.left: 'L1', FootSide.right: 'R1'});
      // The scan is released once both found theirs.
      rig.settle(const Duration(seconds: 1));
      expect(rig.central.scanning, isFalse);
    });
  });

  test('the other foot\'s insole seen first: rejected, then this foot\'s '
      'is found', () {
    fakeAsync((async) {
      final rig = FinderRig(async, insoles: [rightBoard(), leftBoard()]);
      rig.left.find();
      rig.settle(const Duration(seconds: 3));
      expect(
        rig.logLines(),
        containsAllInOrder([
          'trying R1',
          'R1 is the right insole; looking further',
          'trying L1',
          "found this foot's insole L1 (calibration TEST-N6)",
        ]),
      );
      expect(rig.callsOn('R1'), isNot(contains(startWrite)));
      expect(rig.leftSource.state.deviceId, 'L1');
      expect(rig.left.state, isA<FinderIdle>());
    });
  });

  test('only the other foot\'s insole: wrong side after the grace time, '
      'and it was never started (rule 8)', () {
    fakeAsync((async) {
      final rig = FinderRig(async, insoles: [rightBoard()]);
      rig.left.find();
      rig.settle(const Duration(seconds: 1));
      expect(rig.left.state, isA<FinderSearching>());
      rig.settle(FootFinder.defaultWrongSideGrace);

      final s = rig.left.state;
      expect(s, isA<FinderWrongSide>());
      expect((s as FinderWrongSide).reportedSide, FootSide.right);
      expect(rig.callsOn('R1'), isNot(contains(startWrite)));
      expect(rig.remembered, isEmpty);
      // The rejected insole is free for the right foot.
      expect(rig.hub.claimedBy('R1'), isNull);
      rig.right.find();
      rig.settle(const Duration(seconds: 2));
      expect(rig.rightSource.state, isA<LinkStreaming>());
    });
  });

  test('nothing advertising: not found after the 20 s window', () {
    fakeAsync((async) {
      final rig = FinderRig(async);
      rig.left.find();
      rig.settle(const Duration(seconds: 19));
      expect(rig.left.state, isA<FinderSearching>());
      rig.settle(const Duration(seconds: 1));
      expect(rig.left.state, isA<FinderNotFound>());
      expect(rig.central.scanning, isFalse);
    });
  });

  test('a board switched on during the window is found', () {
    fakeAsync((async) {
      final board = leftBoard()..advertising = false;
      final rig = FinderRig(async, insoles: [board]);
      rig.left.find();
      rig.settle(const Duration(seconds: 8));
      board.advertising = true;
      rig.settle(const Duration(seconds: 1));
      expect(rig.leftSource.state, isA<LinkStreaming>());
      expect(rig.left.state, isA<FinderIdle>());
    });
  });

  test('"หยุดค้นหา" stops the search and the scan', () {
    fakeAsync((async) {
      final rig = FinderRig(async);
      rig.left.find();
      rig.settle(const Duration(seconds: 2));
      expect(rig.central.scanning, isTrue);
      rig.left.stop();
      rig.settle();
      expect(rig.left.state, isA<FinderIdle>());
      expect(rig.leftSource.state, isA<LinkIdle>());
      rig.settle(const Duration(seconds: 1));
      expect(rig.central.scanning, isFalse);
      // The window timer was cancelled: no "not found" later.
      rig.settle(const Duration(seconds: 30));
      expect(rig.left.state, isA<FinderIdle>());
    });
  });

  test('Bluetooth off mid-search: back to idle; find again once on', () {
    fakeAsync((async) {
      final rig = FinderRig(async);
      rig.left.find();
      rig.settle(const Duration(seconds: 2));
      rig.central.setAdapter(AdapterState.off);
      rig.settle();
      expect(rig.hub.readiness, BleReadiness.bluetoothOff);
      expect(rig.left.state, isA<FinderIdle>());

      // Finding while off does nothing (the screen shows the BT panel).
      rig.left.find();
      rig.settle();
      expect(rig.left.state, isA<FinderIdle>());

      rig.central.add(leftBoard());
      rig.central.setAdapter(AdapterState.on);
      rig.settle();
      rig.left.find();
      rig.settle(const Duration(seconds: 2));
      expect(rig.leftSource.state, isA<LinkStreaming>());
    });
  });

  test(
    'MTU too small: this foot\'s insole is kept, as "connected, no data"',
    () {
      fakeAsync((async) {
        final rig = FinderRig(async, insoles: [leftBoard(mtu: 23)]);
        rig.left.find();
        rig.settle(const Duration(seconds: 2));
        final s = rig.leftSource.state;
        expect(s, isA<LinkProblem>());
        expect((s as LinkProblem).kind, ProblemKind.mtuTooSmall);
        expect(rig.left.state, isA<FinderIdle>());
        expect(rig.remembered[FootSide.left], 'L1');
      });
    },
  );

  test('a failed connect (GATT 133) is tried again within the window', () {
    fakeAsync((async) {
      final rig = FinderRig(async, insoles: [leftBoard()..failConnects = 1]);
      rig.left.find();
      rig.settle(const Duration(seconds: 3));
      expect(rig.leftSource.state, isA<LinkStreaming>());
    });
  });

  test('"ยกเลิกการเชื่อมต่อ" stops streaming; the board stays bound but '
      'is not reconnected at start (S10b)', () {
    fakeAsync((async) {
      final rig = FinderRig(async, insoles: [leftBoard()]);
      rig.left.find();
      rig.settle(const Duration(seconds: 2));
      expect(rig.remembered[FootSide.left], 'L1');
      rig.left.disconnect();
      rig.settle();
      expect(rig.leftSource.state, isA<LinkIdle>());
      expect(rig.remembered[FootSide.left], 'L1');
      expect(rig.boardIds[FootSide.left], 'TEST-N6');
      expect(rig.paused, {FootSide.left});
      expect(rig.callsOn('L1'), contains('write control 02'));
      rig.left.autoConnect();
      rig.settle(const Duration(seconds: 2));
      expect(rig.leftSource.state, isA<LinkIdle>());
      // Connecting again from Connection un-pauses it.
      rig.left.find();
      rig.settle(const Duration(seconds: 2));
      expect(rig.leftSource.state, isA<LinkStreaming>());
      expect(rig.paused, isEmpty);
    });
  });

  // S10b, BACKLOG 80 (user decision: bind at pairing, re-pair in
  // Researcher).
  group('board binding', () {
    test('pairing remembers the address and the calibration id', () {
      fakeAsync((async) {
        final rig = FinderRig(async, insoles: [leftBoard(calId: 'SI-L-01')]);
        rig.left.find();
        rig.settle(const Duration(seconds: 2));
        expect(rig.remembered[FootSide.left], 'L1');
        expect(rig.boardIds[FootSide.left], 'SI-L-01');
      });
    });

    test('a bound foot never tries another board of the same foot', () {
      fakeAsync((async) {
        // SR-1's case: the bound board is off, a spare is in range.
        final rig = FinderRig(
          async,
          insoles: [leftBoard(id: 'L2', calId: 'SPARE')],
          bound: {FootSide.left: 'L1'},
          boardIds: {FootSide.left: 'SI-L-01'},
        );
        rig.left.find();
        rig.settle(FootFinder.defaultWindow + const Duration(seconds: 1));
        expect(rig.left.state, isA<FinderNotFound>());
        expect(rig.callsOn('L2'), isEmpty);
        expect(rig.remembered[FootSide.left], 'L1');
      });
    });

    test('the bound address with another calibration id is refused before '
        'START', () {
      fakeAsync((async) {
        final rig = FinderRig(
          async,
          insoles: [leftBoard(calId: 'OTHER-01')],
          bound: {FootSide.left: 'L1'},
          boardIds: {FootSide.left: 'SI-L-01'},
        );
        rig.left.find();
        rig.settle(const Duration(seconds: 3));
        expect(rig.callsOn('L1'), isNot(contains(startWrite)));
        expect(rig.leftSource.state, isNot(isA<LinkStreaming>()));
        expect(
          rig.logLines(),
          contains(contains('bound to calibration SI-L-01')),
        );
        expect(rig.boardIds[FootSide.left], 'SI-L-01');
      });
    });

    test('an address-only binding (before S10b) records its id when it '
        'streams', () {
      fakeAsync((async) {
        final rig = FinderRig(
          async,
          insoles: [leftBoard(calId: 'SI-L-01')],
          bound: {FootSide.left: 'L1'},
        );
        rig.left.autoConnect();
        rig.settle(const Duration(seconds: 3));
        expect(rig.leftSource.state, isA<LinkStreaming>());
        expect(rig.boardIds[FootSide.left], 'SI-L-01');
      });
    });

    test('re-pair forgets the old (unpowered) board and binds the one that '
        'answers; "not this board" skips it', () {
      fakeAsync((async) {
        // S11-2's case: left bound to an old board that is switched off.
        final rig = FinderRig(
          async,
          insoles: [
            leftBoard(id: 'L2', calId: 'SPARE'),
            leftBoard(id: 'L3', calId: 'SI-L-01'),
          ],
          bound: {FootSide.left: 'L-OLD'},
          boardIds: {FootSide.left: 'OLD-01'},
        );
        rig.left.repair();
        rig.settle(const Duration(seconds: 3));
        expect(rig.remembered[FootSide.left], 'L2');
        expect(rig.boardIds[FootSide.left], 'SPARE');
        // The researcher sees "SPARE": not the study's board.
        rig.left.repair(notThis: 'L2');
        rig.settle(const Duration(seconds: 3));
        expect(rig.remembered[FootSide.left], 'L3');
        expect(rig.boardIds[FootSide.left], 'SI-L-01');
        expect(rig.leftSource.state.deviceId, 'L3');
        expect(rig.leftSource.state, isA<LinkStreaming>());
      });
    });

    test('re-pair with Bluetooth off keeps the binding and says so', () {
      fakeAsync((async) {
        final rig = FinderRig(
          async,
          insoles: [leftBoard(calId: 'SI-L-01')],
          bound: {FootSide.left: 'L1'},
          boardIds: {FootSide.left: 'SI-L-01'},
        );
        rig.central.setAdapter(AdapterState.off);
        rig.settle();
        bool? started;
        rig.left.repair().then((v) => started = v);
        rig.settle(const Duration(seconds: 5));
        expect(started, isFalse);
        expect(rig.remembered[FootSide.left], 'L1');
        expect(rig.boardIds[FootSide.left], 'SI-L-01');
        expect(rig.left.state, isNot(isA<FinderSearching>()));
        expect(
          rig.logLines(),
          contains(contains('re-pair: Bluetooth not ready')),
        );
      });
    });
  });

  group('auto-reconnect and its record (BACKLOG 45)', () {
    test('at app start the remembered insole reconnects, and is logged', () {
      fakeAsync((async) {
        final rig = FinderRig(
          async,
          insoles: [leftBoard()],
          bound: {FootSide.left: 'L1'},
        );
        rig.left.autoConnect();
        rig.right.autoConnect(); // nothing remembered: does nothing
        rig.settle(const Duration(seconds: 2));

        expect(rig.leftSource.state, isA<LinkStreaming>());
        expect(rig.rightSource.state, isA<LinkIdle>());
        final r = rig.left.reconnects;
        expect(r.attempts, 1);
        expect(r.succeeded, 1);
        expect(r.pending, isFalse);
        expect(r.history.single.reason, 'app start');
        expect(r.history.single.outcome, 'streaming');
        expect(rig.right.reconnects.attempts, 0);
        expect(
          rig.logLines(),
          containsAllInOrder([
            'auto-reconnect #1 (app start) to L1',
            startsWith('auto-reconnect #1 → streaming after'),
          ]),
        );
      });
    });

    test('BACKLOG 91: a bound board switched on hours after the app '
        'started is still found, though Android downgrades a 30-min scan', () {
      fakeAsync((async) {
        final board = leftBoard()..advertising = false;
        final rig = FinderRig(
          async,
          insoles: [board],
          bound: {FootSide.left: 'L1'},
        );
        rig.central.downgradeAfter = const Duration(minutes: 30);
        rig.left.autoConnect();
        rig.settle(const Duration(hours: 4));
        expect(rig.leftSource.state, isNot(isA<LinkStreaming>()));

        // The board comes on 4 h later: found within one refresh period.
        board.advertising = true;
        rig.settle(BleHub.scanRefreshAfter + const Duration(seconds: 5));
        expect(rig.leftSource.state, isA<LinkStreaming>());
        expect(
          rig.logLines(),
          contains(startsWith('scan refresh: restarting after 25 min')),
        );

        // Every start is filtered by our service, and Android's limit of
        // 5 starts per 30 s is never reached.
        expect(rig.central.scanFilters, everyElement(BleUuids.service));
        final starts = [
          for (final e in rig.log.entries)
            if (e.message == 'scan started') e.at,
        ]..sort();
        expect(starts.length, greaterThan(8));
        for (var i = 0; i + BleHub.maxScanStarts < starts.length; i++) {
          expect(
            starts[i + BleHub.maxScanStarts].difference(starts[i]),
            greaterThanOrEqualTo(BleHub.scanStartWindow),
          );
        }

        // Streaming, nobody needs the scan: it stays stopped, no refresh.
        final count = rig.central.scanStarts;
        rig.settle(const Duration(hours: 2));
        expect(rig.central.scanning, isFalse);
        expect(rig.central.scanStarts, count);
      });
    });

    test('without the refresh the downgraded scan never finds the board '
        '(the fake reproduces the Note 10)', () {
      fakeAsync((async) {
        final board = leftBoard()..advertising = false;
        final rig = FinderRig(async, insoles: [board]);
        rig.central.downgradeAfter = const Duration(minutes: 30);
        // Scan directly, never restarted: the 02:51 scan of report 046.
        unawaited(rig.central.startScan(serviceUuid: BleUuids.service));
        final seen = <String>[];
        rig.central.sightings.listen((s) => seen.add(s.deviceId));
        rig.settle(const Duration(minutes: 31));
        board.advertising = true;
        rig.settle(const Duration(minutes: 10));
        expect(seen, isEmpty);
      });
    });

    test('a lost link: attempt, failed tries and the time to streaming', () {
      fakeAsync((async) {
        final board = leftBoard();
        final rig = FinderRig(async, insoles: [board]);
        rig.left.find();
        rig.settle(const Duration(seconds: 2));
        expect(rig.left.reconnects.attempts, 0);

        // Power cycle: the link drops, and the board is away for 6 s.
        board.advertising = false;
        board.link!.drop();
        rig.settle();
        expect(rig.left.reconnects.pending, isTrue);
        expect(rig.left.reconnects.reason, 'link lost');
        rig.settle(const Duration(seconds: 6));
        board.advertising = true;
        rig.settle(const Duration(seconds: 2));

        expect(rig.leftSource.state, isA<LinkStreaming>());
        final r = rig.left.reconnects;
        expect(r.attempts, 1);
        expect(r.succeeded, 1);
        expect(r.lastDuration!.inSeconds, inInclusiveRange(6, 8));
        expect(rig.logLines(), contains('auto-reconnect #1 (link lost) to L1'));
      });
    });

    test('the user disconnecting ends a pending attempt as cancelled', () {
      fakeAsync((async) {
        final rig = FinderRig(async, bound: {FootSide.left: 'L1'});
        rig.left.autoConnect();
        rig.settle(const Duration(seconds: 5));
        expect(rig.leftSource.state, isA<LinkSearching>());
        rig.left.stop();
        rig.settle();
        expect(rig.left.reconnects.history.single.outcome, 'cancelled');
        // Stopping a search keeps the insole for the next app start.
        expect(rig.remembered[FootSide.left], 'L1');
      });
    });
  });
}
