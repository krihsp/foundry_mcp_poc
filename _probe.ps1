$ErrorActionPreference='Continue'
$base='http://127.0.0.1:8765'
function Hit($label, $method, $path, $body) {
  Write-Host ""
  Write-Host "===== $label  $method $path ====="
  try {
    if ($body) {
      $r = Invoke-WebRequest -Uri "$base$path" -Method $method -ContentType 'application/json' -Body $body -UseBasicParsing -TimeoutSec 15
    } else {
      $r = Invoke-WebRequest -Uri "$base$path" -Method $method -UseBasicParsing -TimeoutSec 15
    }
    Write-Host "STATUS=$($r.StatusCode)"
    $b = $r.Content
    if ($b.Length -gt 500) { $b = $b.Substring(0,500) + '...(truncated)' }
    Write-Host "BODY=$b"
  } catch {
    $resp = $_.Exception.Response
    if ($resp) { Write-Host "STATUS=$([int]$resp.StatusCode)" } else { Write-Host "STATUS=ERR" }
    Write-Host "BODY=$($_.ErrorDetails.Message)"
  }
}
Hit 'a-health'             'GET'  '/healthz' $null
Hit 'b-list-tools'         'GET'  '/mcp/tools' $null
Hit 'c-tool-descriptor'    'GET'  '/mcp/tools/draft_email_by_llm' $null
Hit 'd-unknown-tool-GET'   'GET'  '/mcp/tools/does_not_exist' $null
Hit 'e-unknown-tool-POST'  'POST' '/mcp/tools/does_not_exist/invoke' '{}'
Hit 'f-bad-args-type'      'POST' '/mcp/tools/draft_email_by_llm/invoke' '{"arguments": "not an object"}'
Hit 'g-missing-required'   'POST' '/mcp/tools/draft_email_by_llm/invoke' '{"arguments": {}}'
Hit 'h-wrapped-args'       'POST' '/mcp/tools/draft_email_by_llm/invoke' '{"arguments": {"email_context": "{\"subject\":\"hi\",\"body\":\"<p>t</p>\"}", "recipient_emails": ["a@b.com"]}}'
Hit 'i-flat-args'          'POST' '/mcp/tools/draft_email_by_llm/invoke' '{"email_context": "{\"subject\":\"hi\",\"body\":\"<p>t</p>\"}", "recipient_emails": ["a@b.com"]}'
Hit 'j-itsm-no-creds'      'POST' '/mcp/tools/get_team_open_incidents/invoke' '{"arguments": {"team_name": "Demo"}}'
Hit 'k-openapi-docs'       'GET'  '/openapi.json' $null
