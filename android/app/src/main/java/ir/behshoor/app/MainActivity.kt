package ir.behshoor.app

import android.os.Bundle
import android.os.Handler
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException

private const val API = "https://behshoor-server.onrender.com"
private val http = OkHttpClient()
private val jsonType = "application/json; charset=utf-8".toMediaType()

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { BehshoorApp() }
    }
}

@Composable
fun BehshoorApp() {
    var role by remember { mutableStateOf("driver") }
    var username by remember { mutableStateOf("") }
    var pin by remember { mutableStateOf("") }
    var token by remember { mutableStateOf<String?>(null) }
    var name by remember { mutableStateOf("") }
    var message by remember { mutableStateOf("برای ورود، اطلاعات حساب را وارد کنید") }
    var routes by remember { mutableStateOf(listOf<JSONObject>()) }
    var customers by remember { mutableStateOf(listOf<JSONObject>()) }
    var customerName by remember { mutableStateOf("") }
    var customerAddress by remember { mutableStateOf("") }
    var newRouteCustomer by remember { mutableStateOf("") }

    fun call(path: String, method: String = "GET", body: JSONObject? = null, auth: String? = token, done: (Int, String) -> Unit) {
        val builder = Request.Builder().url(API + path)
        if (auth != null) builder.header("Authorization", "Bearer $auth")
        if (body != null) builder.method(method, body.toString().toRequestBody(jsonType))
        else if (method != "GET") builder.method(method, ByteArray(0).toRequestBody(null))
        http.newCall(builder.build()).enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) { Handler(Looper.getMainLooper()).post { done(0, e.message ?: "خطای ارتباط") } }
            override fun onResponse(call: Call, response: Response) {
                val text = response.body?.string().orEmpty()
                Handler(Looper.getMainLooper()).post { done(response.code, text) }
            }
        })
    }

    fun refresh() {
        call("/api/v2/routes") { code, text ->
            if (code == 200) {
                val a = JSONArray(text); routes = (0 until a.length()).map { a.getJSONObject(it) }
            } else message = "خطا در دریافت مسیرها: $text"
        }
        if (role == "manager") call("/api/v2/customers") { code, text ->
            if (code == 200) { val a=JSONArray(text); customers=(0 until a.length()).map{a.getJSONObject(it)} }
        }
    }

    MaterialTheme {
        Surface(Modifier.fillMaxSize()) {
            if (token == null) {
                Column(Modifier.fillMaxSize().padding(22.dp), verticalArrangement = Arrangement.Center) {
                    Text("بهشور", style = MaterialTheme.typography.headlineLarge)
                    Text("سامانه مدیریت ارسال و رانندگان")
                    Spacer(Modifier.height(20.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        FilterChip(selected=role=="manager",onClick={role="manager"},label={Text("مدیر")})
                        FilterChip(selected=role=="driver",onClick={role="driver"},label={Text("راننده")})
                    }
                    OutlinedTextField(username,{username=it},label={Text("نام کاربری")},modifier=Modifier.fillMaxWidth())
                    OutlinedTextField(pin,{pin=it},label={Text("رمز یا کد ورود")},visualTransformation=PasswordVisualTransformation(),modifier=Modifier.fillMaxWidth())
                    Spacer(Modifier.height(12.dp))
                    Button(onClick={
                        message="در حال ورود..."
                        val data=JSONObject().put("role",role).put("username",username).put("pin",pin)
                        call("/api/v2/login","POST",data,null){code,text->
                            if(code==200){val o=JSONObject(text);token=o.getString("token");name=o.optString("name");message="خوش آمدید"}
                            else message=try{JSONObject(text).optString("error","ورود ناموفق")}catch(_:Exception){"ارتباط با سرور برقرار نشد"}
                        }
                    },modifier=Modifier.fillMaxWidth()) { Text("ورود") }
                    Spacer(Modifier.height(8.dp)); Text(message)
                }
            } else {
                Column(Modifier.fillMaxSize().padding(16.dp)) {
                    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween) {
                        Column { Text("بهشور",style=MaterialTheme.typography.headlineMedium); Text(name) }
                        TextButton(onClick={call("/api/v2/logout","POST"){_,_->};token=null;routes=emptyList()}){Text("خروج")}
                    }
                    Spacer(Modifier.height(8.dp))
                    if(role=="manager") {
                        Text("ثبت مشتری",style=MaterialTheme.typography.titleMedium)
                        OutlinedTextField(customerName,{customerName=it},label={Text("نام مشتری")},modifier=Modifier.fillMaxWidth())
                        OutlinedTextField(customerAddress,{customerAddress=it},label={Text("آدرس")},modifier=Modifier.fillMaxWidth())
                        Button(onClick={
                            call("/api/v2/customers","POST",JSONObject().put("name",customerName).put("address",customerAddress)){code,text->
                                message=if(code==201) "مشتری ثبت شد" else text
                                if(code==201){customerName="";customerAddress="";refresh()}
                            }
                        }){Text("ثبت مشتری")}
                        Spacer(Modifier.height(10.dp))
                        Text("ایجاد مسیر",style=MaterialTheme.typography.titleMedium)
                        if(customers.isNotEmpty()) {
                            var selected by remember { mutableStateOf(customers.first().optInt("id").toString()) }
                            Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                                OutlinedTextField(selected,{selected=it},label={Text("شناسه مشتری")},modifier=Modifier.weight(1f))
                                Button(onClick={call("/api/v2/routes","POST",JSONObject().put("customer_id",selected.toIntOrNull() ?: -1)){code,text->message=if(code==201)"مسیر ایجاد شد" else text;refresh()}}){Text("ایجاد")}
                            }
                        } else Text("ابتدا مشتری ثبت کنید.")
                    }
                    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween) {
                        Text(if(role=="manager")"مسیرها و وضعیت ارسال" else "مسیرهای قابل انتخاب",style=MaterialTheme.typography.titleMedium)
                        TextButton(onClick={ { refresh() } }){Text("به‌روزرسانی")}
                    }
                    LazyColumn(Modifier.weight(1f)) {
                        items(routes) { r ->
                            Card(Modifier.fillMaxWidth().padding(vertical=4.dp)) {
                                Column(Modifier.padding(12.dp)) {
                                    Text(r.optString("customer_name"),style=MaterialTheme.typography.titleMedium)
                                    Text("مسیر #${r.optInt("id")}  •  وضعیت: ${r.optString("status")}")
                                    if(role=="driver" && r.optString("status")=="available") {
                                        Button(onClick={call("/api/v2/routes/${r.optInt("id")}/claim","POST",JSONObject()){code,text->message=if(code==200)"مسیر انتخاب شد" else text;refresh()}}){Text("انتخاب مسیر")}
                                    } else if(role=="driver" && r.optString("status")=="assigned") {
                                        Text(r.optString("address"))
                                        Button(onClick={call("/api/v2/routes/${r.optInt("id")}/deliver","POST",JSONObject()){code,text->message=if(code==200)"تحویل ثبت شد" else text;refresh()}}){Text("تحویل بار")}
                                    }
                                }
                            }
                        }
                    }
                    Text(message,style=MaterialTheme.typography.bodySmall)
                }
                LaunchedEffect(token) { refresh() }
            }
        }
    }
}
