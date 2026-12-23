$ErrorActionPreference = 'Stop'

$rg   = $env:AZURE_RESOURCE_GROUP
$app  = $env:AZURE_FUNCTION_APP_NAME
$apim = $env:APIM_NAME

Write-Host "Fetching the mcp_extension key from $app..."
$key = $null
for ($i = 1; $i -le 10 -and -not $key; $i++) {
    $key = az functionapp keys list --resource-group $rg --name $app --query systemKeys.mcp_extension --output tsv
    if (-not $key) {
        Write-Host "Key not ready yet (attempt $i of 10). Waiting 15 seconds..."
        Start-Sleep -Seconds 15
    }
}
if (-not $key) {
    throw "The mcp_extension key wasn't found. Call the function once, then run: azd hooks run postdeploy"
}

az apim nv update --resource-group $rg --service-name $apim --named-value-id function-mcp-key --value $key --secret true --output none
Write-Host "Updated APIM named value 'function-mcp-key'."

Write-Host "Restarting $app so telemetry connects with its permissions in place..."
az functionapp restart --resource-group $rg --name $app --output none
Write-Host "Restart complete."