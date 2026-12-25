$api = "http://localhost:8000/api"
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$t = (Invoke-RestMethod -Method Post "$api/eval/token" -ContentType "application/json" -Body $body).token
$h = @{Authorization = "Bearer $t"}
$found = Invoke-RestMethod "$api/restaurants?max_price=300" -Headers $h
$dish = $found[0].dishes[0].dish_id
$item = @{dish_id = $dish; quantity = 1} | ConvertTo-Json
Invoke-RestMethod -Method Post "$api/cart" -Headers $h -ContentType "application/json" -Body $item | Format-List
$p = Invoke-RestMethod -Method Post "$api/orders/preview" -Headers $h
$order = @{confirmation_id = $p.confirmation_id} | ConvertTo-Json
Invoke-RestMethod -Method Post "$api/orders" -Headers $h -ContentType "application/json" -Body $order | Format-List
Write-Host "Reusing the same confirmation (this MUST fail):"
Invoke-RestMethod -Method Post "$api/orders" -Headers $h -ContentType "application/json" -Body $order
