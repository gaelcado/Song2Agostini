"""Independent final-artifact verifier. Full reference data stays on this side."""
import json
import math
from collections import Counter
import subprocess
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path
import pretty_midi
from .files import ROOT,load,write,digest,find_tool
from .verification import evaluate_files

DRUM_CLASS = {35: 'kick', 36: 'kick', 37: 'snare', 38: 'snare', 39: 'snare', 40: 'snare',
              42: 'hi-hat', 44: 'hi-hat', 46: 'hi-hat',
              **{p: 'toms' for p in (41, 43, 45, 47, 48, 50)},
              **{p: 'cymbals' for p in (49, 51, 52, 53, 55, 57, 59)}}


def verify_final(directory,reference=None):
    directory=Path(directory).resolve()
    private=ROOT/'work/verification'/directory.name;private.mkdir(parents=True,exist_ok=True)
    feedback={'schema_version':1,'piece_id':None,'integrity':'failed','musical_fidelity':None,
              'visual_review':'requires_independent_review','rhythmic_grid':'draft',
              'reason':'Référence symbolique validée, couverture et alignement requis.'}
    try:
        production=load(directory/'production.json');feedback['piece_id']=production['piece_id']
        record_path=directory/'record.json'
        if record_path.is_file():
            record=load(record_path)
            if (record['id']!=directory.name or record['piece_id']!=production['piece_id']
                or record.get('audio_sha256')!=production.get('audio_sha256')
                or record.get('synthetic',False)!=production.get('synthetic',False)
                or record['status']!='awaiting_verification'
                or any(production.get('config',{}).get(key)!=value for key,value in record.get('config',{}).items())):
                raise ValueError('Registre incompatible avec la production figée')
        paths={key:Path(value) for key,value in production['artifacts'].items()}
        if any(not p.resolve().is_relative_to(directory) for p in paths.values()):raise ValueError('Artefact hors dossier')
        if production['status']!='completed':raise ValueError('Production incomplète')
        hashes={key:digest(p) for key,p in paths.items()}
        if hashes!=production['artifact_sha256']:raise ValueError('Artefact modifié depuis production')
        xml=ET.parse(paths['musicxml'])
        if xml.findall('.//pitch') or not xml.findall('.//clef/sign') or any(n.text!='percussion' for n in xml.findall('.//clef/sign')):
            raise ValueError('Notation non exclusivement percussive')
        raw=pretty_midi.PrettyMIDI(str(paths['raw_midi']));quant=pretty_midi.PrettyMIDI(str(paths['midi']))
        if any(not part.is_drum for midi in (raw,quant) for part in midi.instruments):raise ValueError('Piste mélodique')
        raw_count=sum(len(part.notes) for part in raw.instruments);quant_count=sum(len(part.notes) for part in quant.instruments)
        if raw_count!=quant_count:raise ValueError('Suppression de coups non déclarée dans MIDI')
        events=load(directory/'events.json')
        if len(events['events'])!=raw_count or events['piece_id']!=production['piece_id']:raise ValueError('JSON/MIDI incompatible')
        if any(type(e['pitch']) is not int or e['pitch'] not in DRUM_CLASS
               or e.get('class') != DRUM_CLASS[e['pitch']] for e in events['events']):
            raise ValueError('Classe JSON incompatible avec instrument MIDI')
        expected=sorted((int(e['pitch']),float(e['time'])) for e in events['events'])
        actual=sorted((n.pitch,n.start) for p in raw.instruments for n in p.notes)
        if any(not math.isfinite(t) or p!=q or abs(t-u)>.005 for (p,t),(q,u) in zip(expected,actual)):
            raise ValueError('Notes ou instants JSON/MIDI incompatibles')
        raw_pitches=Counter(n.pitch for p in raw.instruments for n in p.notes)
        quant_pitches=Counter(n.pitch for p in quant.instruments for n in p.notes)
        if production.get('config',{}).get('cymbal_streams_as_ride'):
            # Declared notation policy may change crash 49 to ride 51 only.
            changed=raw_pitches[49]-quant_pitches[49]
            if changed<0:raise ValueError('Conversion de cymbales inversée')
            raw_pitches[49]-=changed;raw_pitches[51]+=changed
        if raw_pitches!=quant_pitches:
            raise ValueError('Instruments modifiés par la quantification')
        notation=load(directory/'notation/notation.json')
        if not notation['musicxml_audit']['valid']:raise ValueError('Audit de notation invalide')
        info=subprocess.run([find_tool('pdfinfo') or 'pdfinfo',str(paths['pdf'])],check=True,capture_output=True,text=True,timeout=30).stdout
        pages=int(next(line.split(':')[1] for line in info.splitlines() if line.startswith('Pages:')))
        if pages<1:raise ValueError('PDF vide')
        feedback.update(integrity='passed',artifact_sha256=hashes,
                        prediction_stats={'raw_hits':raw_count,'quantized_hits':quant_count,'pdf_pages':pages,
                            'displayed_measures':notation.get('displayed_measures'),'expanded_measures':notation['measures'],
                            'quantization':notation.get('quality',{})})
        review_path=directory/'agent-feedback.json'
        if review_path.is_file():
            review=load(review_path)
            if review.get('artifact_sha256')==hashes and review.get('piece_id')==production['piece_id']:
                feedback['visual_review']=review.get('status','requires_independent_review')
                feedback['agent_review_id']=review.get('review_id')
        if reference and Path(reference).is_file():
            ref=load(reference)
            if not ref.get('synthetic',False) and not ref.get('alignment_fixed',False):
                raise ValueError('Alignement de référence non fixé')
            feedback['musical_fidelity']=evaluate_files(reference,directory/'events.json',directory.name+'-events')
            feedback['reason']=None
    except Exception:
        (private/'verification-error.log').write_text(traceback.format_exc())
        if feedback['integrity']=='failed':feedback['reason']='Contrôle des artefacts échoué ; détails réservés au vérificateur.'
    write(private/'final-feedback.json',feedback)
    write(directory/'final-feedback.json',feedback)
    return feedback
