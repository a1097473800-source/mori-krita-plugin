"""Compatibility release checks in Krita, using synthetic data and mock clients."""
import importlib
import io
import json
from pathlib import Path
import unittest


def main(arguments):
    output = Path(arguments[0])
    output.mkdir(parents=True, exist_ok=True)
    reports = {}
    for name in ('test_gateway', 'test_cloud_gateway', 'test_feature_compat', 'test_api',
                 'test_session_store', 'test_transport', 'test_reference_encoding',
                 'test_auto_source', 'test_import_aspect', 'test_image_mapping',
                 'test_web_updates', 'test_plugin_updates',
                 'test_browser_login', 'test_webview_lifecycle', 'test_docker_lifecycle'):
        stream = io.StringIO()
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromModule(importlib.import_module(name)))
        (output / (name + '.txt')).write_text(stream.getvalue(), encoding='utf-8')
        reports[name] = {'passed': result.wasSuccessful(), 'tests': result.testsRun,
                         'failures': len(result.failures), 'errors': len(result.errors),
                         'skipped': len(result.skipped)}
    from run_krita_smoke import main as native_bridge
    reports['native_bridge'] = native_bridge([str(output / 'native-bridge')])
    summary = {'passed': all(value['passed'] for value in reports.values()),
               'tests': sum(value.get('tests', 0) for value in reports.values()),
               'reports': reports, 'paid_model_calls': 0}
    (output / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
