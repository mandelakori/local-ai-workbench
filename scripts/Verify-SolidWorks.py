"""Verify the installed SolidWorks stdio bridge on a disposable part."""

import argparse
import asyncio
import json
import math
import os
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


ROOT = Path(__file__).resolve().parents[1]
LOCALAI = Path(os.environ['USERPROFILE']) / 'LocalAI'
BRIDGE = LOCALAI / 'scripts/solidworks-stdio.py'
PYTHON = LOCALAI / 'SolidworksMCP-python/.venv/Scripts/python.exe'
TOOLS = {'list_open_documents', 'get_active_model', 'create_part', 'create_sketch', 'exit_sketch',
         'add_line', 'add_circle', 'add_rectangle', 'add_sketch_dimension', 'create_extrusion',
         'create_cut_extrude', 'list_features', 'get_dimension', 'set_dimension', 'undo',
         'add_fillet', 'add_chamfer', 'get_mass_properties', 'analyze_geometry', 'validate_geometry',
         'get_model_info', 'get_part_info', 'close_model', 'open_model', 'save_part', 'export_step'}


def result_payload(result):
    if result.structured_content is not None:
        return result.structured_content
    return json.loads(next(item.text for item in result.content if item.type == 'text'))


async def discovery(session, schemas):
    for name in sorted(TOOLS & schemas.keys()):
        schema = schemas[name]
        fields = list(schema.get('$defs', {}).values()) or [schema]
        print(name, json.dumps({prop: value.get('description') for field in fields
                               for prop, value in field.get('properties', {}).items()}), flush=True)
    for name in ('list_open_documents', 'get_active_model', 'get_model_info'):
        if name in schemas and not schemas[name].get('required'):
            result = result_payload(await session.call_tool(name, {}))
            if name == 'list_open_documents' and result.get('status') != 'success':
                raise RuntimeError('SolidWorks did not return an open-document list.')
            print(name, 'top-level keys:', sorted(result.keys()) if isinstance(result, dict) else type(result).__name__, flush=True)


class Coupon:
    def __init__(self, session, directory):
        self.session = session
        self.part = directory / 'Workbench-acceptance.SLDPRT'
        self.step = directory / 'Workbench-acceptance.step'
        self.title = None
        self.evidence = {'directory': directory.name, 'operations': {}, 'passed': False}

    async def call(self, name, arguments=None, expected_error=False):
        payload = result_payload(await self.session.call_tool(name, {} if arguments is None else {'input_data': arguments}))
        status = payload.get('status')
        if expected_error:
            assert status == 'error', (name, payload)
        elif status != 'success':
            raise RuntimeError(f'{name}: {payload.get("message", payload)}')
        return payload

    async def documents(self):
        return (await self.call('list_open_documents'))['documents']

    async def require_active(self):
        active = next((doc for doc in await self.documents() if doc.get('is_active')), None)
        if not active:
            raise RuntimeError('No active document. No modeling operation performed.')
        path = active.get('path') or ''
        disposable = Path(path).resolve() == self.part.resolve() if path else active['title'] == self.title
        if not disposable or active['type'].casefold() != 'part':
            raise RuntimeError('The active document is outside the disposable test. No modeling operation performed.')

    async def apply(self, name, arguments=None):
        await self.require_active()
        return await self.call(name, arguments)

    async def volume(self):
        return (await self.mass_properties())['volume']['value']

    async def mass_properties(self):
        return (await self.apply('get_mass_properties'))['mass_properties']

    async def features(self):
        return (await self.apply('list_features', {}))['features']

    async def run(self):
        ops = self.evidence['operations']
        before = {(doc['title'], doc.get('path') or '') for doc in await self.documents()}
        created = await self.call('create_part', {'name': self.part.stem, 'units': 'mm'})
        self.title = created['part']['name']
        assert (self.title, '') not in before
        await self.require_active()
        ops['part_creation'] = True
        await self.apply('create_sketch', {'plane': 'Top'})
        lines = []
        for x1, y1, x2, y2 in ((0, 0, 30, 0), (0, 30, 0, 0), (30, 0, 30, 30), (30, 30, 0, 30)):
            lines.append((await self.apply('add_line', {'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2}))['line']['id'])
        dimensions = []
        for line in lines[:2]:
            result = await self.apply('add_sketch_dimension', {'entity1': line, 'dimension_type': 'linear', 'value': 30})
            dimensions.append(result['dimension']['id'])
        ops['sketch_dimensions'] = dimensions
        await self.apply('exit_sketch')
        sketch_names = [row['name'] for row in await self.features() if row.get('type') == 'ProfileFeature']
        assert len(sketch_names) == 1, sketch_names
        await self.apply('create_extrusion', {'sketch_name': sketch_names[0], 'depth': 15})
        block = await self.mass_properties()
        extruded_volume = block['volume']['value']
        assert math.isclose(extruded_volume, 13500.0, abs_tol=0.02), extruded_volume
        ops['extrusion_volume_mm3'] = extruded_volume
        center = [block['center_of_mass'][axis] for axis in 'xyz']
        edge = [value / 1000 if math.isclose(abs(value), 7.5, abs_tol=0.01) else 0 for value in center]
        assert sum(bool(value) for value in edge) == 1, center
        existing_features = {row['name'] for row in await self.features()}
        fillet = await self.apply('add_fillet', {'radius': 0.5, 'edge_names': [','.join(map(str, edge))]})
        removed = extruded_volume - await self.volume()
        added = [row['name'] for row in await self.features() if row['name'] not in existing_features]
        # A straight edge of the unmodified cuboid has an analytic volume delta.
        expected = 15 * 0.5**2 * (1 - math.pi / 4)
        ops['fillet'] = {'edge_xyz_m': edge, 'removed_mm3': removed, 'expected_mm3': expected,
                         'reported_name': fillet['fillet']['name'], 'added_features': added,
                         'verified': any('fillet' in name.casefold() for name in added)
                         and math.isclose(removed, expected, abs_tol=0.035)}
        await self.apply('undo', {'count': 1})
        assert math.isclose(await self.volume(), extruded_volume, abs_tol=0.02)

        boss = next(row['name'] for row in await self.features() if 'Boss-Extrude' in row['name'])
        dimension = f'D1@{boss}'
        await self.require_active()
        missing = await self.call('get_dimension', {'name': 'D999@NoSuchWorkbenchFeature'}, expected_error=True)
        ops['expected_error'] = missing.get('message', 'unknown dimension rejected')
        set_value = await self.apply('set_dimension', {'name': dimension, 'value': 17})
        read_back = await self.apply('get_dimension', {'name': dimension})
        changed_volume = await self.volume()
        assert math.isclose(read_back['dimension']['value'], 17, abs_tol=0.001), (set_value, read_back)
        assert math.isclose(changed_volume, 15300.0, abs_tol=0.02), changed_volume
        ops['changed_dimension_mm'] = read_back['dimension']['value']
        await self.apply('undo', {'count': 1})
        undone = await self.volume()
        assert math.isclose(undone, extruded_volume, abs_tol=0.02), undone
        ops['undo_volume_mm3'] = undone

        await self.apply('create_sketch', {'plane': 'Top'})
        circle = (await self.apply('add_circle', {'center_x': 15, 'center_y': 15, 'radius': 2.75}))['circle']['id']
        await self.apply('add_sketch_dimension', {'entity1': circle, 'dimension_type': 'diameter', 'value': 5.5})
        await self.apply('exit_sketch')
        cut_sketch = next(row['name'] for row in await self.features()
                          if row.get('type') == 'ProfileFeature' and row['name'] not in sketch_names)
        await self.apply('create_cut_extrude', {'sketch_name': cut_sketch, 'depth': 6})
        cut_volume = await self.volume()
        assert math.isclose(extruded_volume - cut_volume, math.pi * 2.75**2 * 6, abs_tol=0.02), cut_volume
        ops['cut_volume_mm3'] = cut_volume

        await self.apply('add_chamfer', {'distance': 0.5, 'edge_names': ['face:0.005,0.005,0.0']})
        chamfered = await self.volume()
        assert 13.8 < cut_volume - chamfered < 18, (cut_volume, chamfered)
        ops['chamfer_removed_mm3'] = cut_volume - chamfered
        feature_names = [row['name'] for row in await self.features()]
        assert all(any(part in name.casefold() for name in feature_names)
                   for part in ('boss-extrude', 'cut-extrude', 'chamfer')), feature_names
        ops['feature_tree'] = feature_names

        await self.apply('save_part', {'file_path': str(self.part)})
        assert self.part.stat().st_size > 0
        ops['part_bytes'] = self.part.stat().st_size
        await self.apply('close_model', {'save': False})
        assert all((doc.get('path') or '').casefold() != str(self.part).casefold() for doc in await self.documents())
        await self.call('open_model', {'file_path': str(self.part)})
        reopened = await self.volume()
        assert math.isclose(reopened, chamfered, abs_tol=0.02), reopened
        ops['reopened_volume_mm3'] = reopened
        await self.apply('export_step', {'file_path': str(self.step), 'format_type': 'step'})
        data = self.step.read_bytes()
        assert data.lstrip().startswith(b'ISO-10303-21;') and b'END-ISO-10303-21;' in data
        ops['step_bytes'] = len(data)
        after = {(doc['title'], doc.get('path') or '') for doc in await self.documents()}
        assert before <= after, 'Pre-existing documents changed during the test.'
        self.evidence['passed'] = ops['fillet']['verified']


async def main(options):
    (ROOT / '.runtime').mkdir(exist_ok=True)
    with (ROOT / '.runtime/solidworks-hardening.log').open('ab') as stderr:
        parameters = StdioServerParameters(command=str(PYTHON), args=[str(BRIDGE)])
        async with stdio_client(parameters, errlog=stderr) as (reader, writer):
            async with ClientSession(reader, writer, read_timeout_seconds=60) as session:
                await session.initialize()
                schemas = {item.name: item.input_schema for item in (await session.list_tools()).tools}
                if options.discover:
                    await discovery(session, schemas)
                    return
                if options.agent:
                    await agent_check(session, options.port)
                    return
                directory = Path(tempfile.mkdtemp(prefix='solidworks-acceptance-', dir=ROOT / '.runtime'))
                coupon = Coupon(session, directory)
                try:
                    await coupon.run()
                except Exception as error:
                    coupon.evidence['error'] = f'{type(error).__name__}: {error}'
                    raise
                finally:
                    record = json.dumps(coupon.evidence, indent=2)
                    (ROOT / 'evidence/solidworks-hardening.json').write_text(record + '\n', encoding='utf-8')
                    print(record, flush=True)


async def agent_check(session, port):
    """Let the model choose operations, then independently grade and roll back its one allowed edit."""
    sys.path.insert(0, str(ROOT))
    from manager import api

    source = json.loads((ROOT / 'evidence/solidworks-hardening.json').read_text(encoding='utf-8'))
    if not source['passed']:
        raise RuntimeError('Run the deterministic SolidWorks checks first.')
    coupon = Coupon(session, ROOT / '.runtime' / source['directory'])
    current = await coupon.documents()
    if not any((doc.get('path') or '').casefold() == str(coupon.part).casefold() for doc in current):
        await coupon.call('open_model', {'file_path': str(coupon.part)})
    await coupon.require_active()
    # A freshly connected bridge may see the COM active document before its
    # own model pointer is initialized. Bind only the already guarded coupon.
    await coupon.call('activate_document', {'title_or_path': str(coupon.part)})
    dimension = 'D1@Boss-Extrude1'
    before = (await coupon.apply('get_dimension', {'name': dimension}))['dimension']['value']
    volume_before = await coupon.volume()
    assert math.isclose(before, 15, abs_tol=0.01)
    schema = {'type': 'string', 'enum': [dimension]}
    functions = {'get_dimension': ({'name': schema}, ['name']), 'list_features': ({}, []),
                 'get_mass_properties': ({}, []),
                 'set_dimension': ({'name': schema, 'value': {'type': 'number', 'enum': [16]}}, ['name', 'value'])}
    tools = [{'type': 'function', 'function': {'name': name, 'parameters': {
        'type': 'object', 'properties': fields, 'required': required, 'additionalProperties': False}}}
             for name, (fields, required) in functions.items()]
    messages = [{'role': 'user', 'content': 'On the disposable SolidWorks coupon only, read the current '
                 'D1@Boss-Extrude1 extrusion depth, then change it to 16 mm. Read that dimension again to verify '
                 'the edit. Use the SolidWorks tools. Do not save or close the part. Report the measured depth.'}]
    requests = []
    observed_edit = False
    error = None
    try:
        for _ in range(7):
            reply = await asyncio.to_thread(api, port, '/v1/chat/completions', {
                'model': 'local-qwen', 'messages': messages, 'tools': tools, 'temperature': 0, 'seed': 42,
                'max_tokens': 256, 'chat_template_kwargs': {'enable_thinking': False}}, 90)
            message = reply['choices'][0]['message']
            calls = message.get('tool_calls') or []
            if not calls:
                break
            messages.append(message)
            for call in calls:
                function = call['function']
                name, arguments = function['name'], json.loads(function['arguments'])
                expected = ({'name': dimension, 'value': 16} if name == 'set_dimension' else
                            {'name': dimension} if name == 'get_dimension' else {})
                if name not in functions or arguments != expected or (observed_edit and name == 'set_dimension'):
                    raise RuntimeError('The model requested an operation outside the disposable acceptance contract.')
                requests.append(name)
                result = await coupon.apply(name, None if name == 'get_mass_properties' else arguments)
                observed_edit |= name == 'set_dimension'
                messages.append({'role': 'tool', 'tool_call_id': call['id'], 'content': json.dumps(result)})
        grade = (await coupon.apply('get_dimension', {'name': dimension}))['dimension']['value']
        assert math.isclose(grade, 16, abs_tol=0.001) and await coupon.volume() > volume_before
        assert requests.count('get_dimension') >= 2 and requests.index('get_dimension') < requests.index('set_dimension')
        assert requests[-1] == 'get_dimension'
    except Exception as failure:
        error = f'{type(failure).__name__}: {failure}'
    finally:
        current = (await coupon.apply('get_dimension', {'name': dimension}))['dimension']['value']
        if not math.isclose(current, before, abs_tol=0.001):
            await coupon.apply('undo', {'count': 1})
        restored = math.isclose(await coupon.volume(), volume_before, abs_tol=0.02)
        record = {'endpoint_port': port, 'tool_sequence': requests, 'independent_grade_passed': error is None,
                  'restored_original_volume': restored, 'original_part_saved_again': False, 'error': error}
        (ROOT / 'evidence/solidworks-model-hardening.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(record), flush=True)
        if error or not restored:
            raise RuntimeError(error or 'The agent-trained disposable edit did not roll back.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--discover', action='store_true')
    parser.add_argument('--agent', action='store_true')
    parser.add_argument('--port', type=int, default=8080)
    asyncio.run(main(parser.parse_args()))
