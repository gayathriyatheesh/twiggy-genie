$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$t = (Invoke-RestMethod -Method Post http://localhost:8000/api/eval/token -ContentType "application/json" -Body $body).token
Write-Host "Authorization header value:  Bearer $t"
