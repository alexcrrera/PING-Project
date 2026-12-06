import unittest
from unittest.mock import Mock, patch

from ping_base.motion import VirtualRover
from ping_base.station import BaseStation
from ping_base.telemetry import RadioBenchSource, SerialTelemetrySource, SimulatedTelemetrySource, TelemetryManager
from ping_base.telemetry.rvr import RoverGroups
from ping_base.orientation import pitch_indicator
from ping_base.dashboard import Dashboard, target_speed_indicator


class RegimeTests(unittest.TestCase):
    def test_virtual_and_radio_bench_controls_cycle_and_populate_the_rgm_group(self):
        for source in (SimulatedTelemetrySource(), RadioBenchSource("COM7")):
            with self.subTest(source=source.name):
                page = self.regime_page(source)
                simulation = page.station.simulated_telemetry
                simulation.poll(0)
                page._refresh_navigation_mode(0)
                page.drive_regime_button.set_text.assert_called_with("TRACTION")
                for tick, (mode, label) in enumerate((
                    ("NAVIGATION_NO_TRACTION", "NO TRACTION"),
                    ("NAVIGATION_OBSTACLE", "OBSTACLE"),
                    ("NAVIGATION_TRACTION", "TRACTION"),
                ), start=1):
                    page._cycle_navigation_mode()
                    for button in (page.drive_regime_button, page.navigation_mode_button):
                        button.set_text.assert_called_with(label)
                        button.set_enabled.assert_called_with(True)
                    sample = simulation.poll(tick / 10)[-1]
                    self.assertEqual(sample.regime_mode, mode)
                    if mode == "NAVIGATION_OBSTACLE":
                        self.assertEqual(simulation.latest_group_frames["RGM"][1], (
                            mode, "1", "0.4", "1", "15", "10", "15", "9999", "0", "50",
                        ))
                        self.assertTrue(sample.regime_dynamic)
                        self.assertEqual(sample.regime_max_velocity_mps, 0.4)
                        self.assertEqual(sample.regime_max_yaw_acceleration_dps2, 10.0)
                        self.assertEqual(sample.regime_max_output_percent, 50.0)
                    else:
                        self.assertTrue(sample.regime_dynamic)
                        self.assertEqual(sample.regime_max_velocity_mps, VirtualRover.MAX_SPEED_MPS)
                    page._refresh_telemetry_monitor(None, tick / 10, simulation)
                    page._text.assert_any_call("group_status_RGM", "Simulated")
                    self.assertIn(f"<dd>{mode}</dd>", page.group_tables["RGM"].set_content.call_args.args[0])

    def test_serial_controls_share_pending_state_until_reported_regime_changes(self):
        source = SerialTelemetrySource("COM7")
        source.transport_connected = True
        page = self.regime_page(source)
        groups = RoverGroups()

        def report(mode, now):
            sample = groups.decode(f"$RVR,RGM,{mode},1,0.5,2,30,2500,15,9999,0,100*".encode(), now)
            page.station.telemetry.state = Mock(sample=sample)

        report("AWAIT", 0)
        with patch.object(source, "send_rover_command", return_value=True) as send:
            page._cycle_navigation_mode()
            page._cycle_navigation_mode()
            send.assert_called_once_with("NAV_MODE:0")
        page.drive_regime_button.set_text.assert_called_with("AWAIT / REQUESTED TRACTION")
        page.drive_regime_button.set_enabled.assert_called_with(False)
        report("NAVIGATION_TRACTION", 1)
        page._refresh_navigation_mode(1)
        page.drive_regime_button.set_text.assert_called_with("TRACTION")
        page.drive_regime_button.set_enabled.assert_called_with(True)

    @staticmethod
    def regime_page(source):
        page = object.__new__(Dashboard)
        page.station = BaseStation(TelemetryManager(source), Mock())
        page._navigation_request = None
        page.navigation_mode_button = Mock()
        page.drive_regime_button = Mock()
        page.group_tables = {"RGM": Mock()}
        page.legacy_group_cards = {}
        page._group_fields = {}
        page._log_source = None
        page._text = Mock()
        return page

    def test_regime_decoding_merging_and_expiry(self):
        groups = RoverGroups()
        sample = groups.decode(b'$RVR,RGM,NAVIGATION_NO_TRACTION,1,0.50,2.00,30.00,2500.00,15.00,9999.00,0.0,100.0*', 0)
        self.assertEqual(sample.regime_mode, 'NAVIGATION_NO_TRACTION')
        self.assertEqual(sample.regime_max_velocity_mps, .5)
        self.assertEqual(sample.regime_pitch_roll_limit_deg, 15)
        self.assertTrue(sample.regime_dynamic)
        sample = groups.decode(b'$RVR,ATVL,0,0,0,0,0*', 2)
        self.assertEqual(sample.regime_max_yaw_rate_dps, 30)
        sample = groups.decode(b'$RVR,ATVL,0,0,0,0,0*', 6)
        self.assertIsNone(sample.regime_max_velocity_mps)

    def test_invalid_limits_do_not_replace_last_valid_regime(self):
        groups = RoverGroups()
        groups.decode(b'$RVR,RGM,TRACTION,1,0.5,2,30,2500,15,9999,0,100*', 0)
        with self.assertRaises(ValueError):
            groups.decode(b'$RVR,RGM,TRACTION,1,0.5,2,30,2500,15,9999,90,10*', 1)
        self.assertEqual(groups.latest_frames['RGM'][0], 0)

    def test_instruments_show_limits_and_estimated_speed(self):
        self.assertIn('data-role="tilt-limits"', pitch_indicator(3, 15))
        self.assertIn('+0.45 m/s', target_speed_indicator(.9, .5))
        self.assertIn('#f17168', target_speed_indicator(-.9, .5))
        self.assertIn('— m/s', target_speed_indicator(.5, None))
        self.assertIn('INPUT UNAVAILABLE', target_speed_indicator(None, .5))
