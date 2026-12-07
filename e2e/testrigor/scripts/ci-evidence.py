"""CI evidence checks. Status reads never start/cancel tests."""
import json,os,pathlib,sys,urllib.request,urllib.error,urllib.parse,xml.etree.ElementTree as ET
TERMINAL={200,229,230}
def validate(cli_exit,cleanup_exit,intended,junit,remote):
    if cli_exit!=0 or cleanup_exit!=0:raise ValueError('CLI or cleanup failed')
    root=ET.fromstring(junit);tests=list(root.iter('testcase'))
    if len(intended['case_ids'])!=1 or intended['flows']!=1 or len(tests)!=1:raise ValueError('Execution scope mismatch')
    if any(list(root.iter(tag)) for tag in ('failure','error','skipped')):raise ValueError('JUnit is not clean')
    def values(name):return [p.attrib['value'] for p in root.iter('properties') if p.attrib.get('name')==name]
    if values('testCaseUuid')!=intended['case_ids'] or values('testSuiteId')!=[intended['suite']]:raise ValueError('JUnit identity mismatch')
    tasks=values('taskId')
    if len(tasks)!=1 or not tasks[0]:raise ValueError('Missing run identity')
    parsed=urllib.parse.urlsplit(remote.get('detailsUrl',''))
    if remote.get('status')!=200 or parsed.scheme!='https' or parsed.hostname!='app.testrigor.com' or parsed.path.rstrip('/').split('/')[-1]!=tasks[0]:raise ValueError('Remote run mismatch or non-passing status')
    return {'task_id':tasks[0],'case_ids':intended['case_ids'],'junit':{'tests':1,'failures':0,'errors':0,'skipped':0},'cli_exit':0,'cleanup_exit':0,'remote_status':200,'formal_reliability_audit':'Separate authorized remote case/flow readback and effective-profile verification required before counting hosted reliability'}
def status(stage,folder):
    suite=os.environ['TESTRIGOR_SUITE_ID']
    if not suite or any(not(c.isalnum() or c in '_-') for c in suite):raise ValueError('Invalid suite ID')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    client=urllib.request.build_opener(NoRedirect())
    request=urllib.request.Request('https://app.testrigor.com/api/v1/apps/'+suite+'/status',headers={'Accept':'application/json','auth-token':os.environ['TESTRIGOR_API_KEY'],'User-Agent':'metasfresh-e2e-ci/1.0'})
    try:
        with client.open(request,timeout=30) as response:
            data=json.load(response)
            http_status=response.status
        url=urllib.parse.urlsplit(data.get('detailsUrl',''))
        data={'status':http_status,'detailsUrl':urllib.parse.urlunsplit((url.scheme,url.netloc,url.path,'',''))}
    except urllib.error.HTTPError as error:data={'status':None,'read_error':'HTTP '+str(error.code)}
    except Exception as error:data={'status':None,'read_error':type(error).__name__}
    baseline=os.environ.get('EXPECTED_BASELINE_TASK_ID')
    baseline_matches=True
    if baseline and stage in ('access','before'):
        run_id=urllib.parse.urlsplit(data.get('detailsUrl','')).path.rstrip('/').split('/')[-1]
        baseline_matches=run_id==baseline
        data['approved_baseline_matches']=baseline_matches
    (folder/(stage+'-status.json')).write_text(json.dumps(data,indent=2),encoding='utf-8')
    terminal=data.get('status') in TERMINAL
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as output:output.write('terminal='+str(terminal).lower()+'\n')
    if not terminal:raise ValueError('Suite active, unknown or unreadable; do not launch or dispose its worker')
    if not baseline_matches:raise ValueError('Suite run changed from approved baseline; do not execute another cloud test')
def main():
    folder=pathlib.Path(os.environ['CI_REPORT_DIR'])
    if sys.argv[1]=='status':status(sys.argv[2],folder)
    elif sys.argv[1]=='validate':
        result=validate(int((folder/'cli.exit').read_text()),int((folder/'cleanup.exit').read_text()),json.loads((folder/'intended.json').read_text()),(folder/'junit.xml').read_bytes(),json.loads((folder/'after-status.json').read_text()))
        (folder/'ci-result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))
    else:raise ValueError('Unknown operation')
if __name__=='__main__':
    try:main()
    except Exception as error:
        print('CI evidence check failed: '+type(error).__name__,file=sys.stderr);raise SystemExit(1)
