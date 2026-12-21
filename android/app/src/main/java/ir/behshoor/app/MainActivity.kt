package ir.behshoor.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp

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
    var message by remember { mutableStateOf("برای ورود، اطلاعات حساب را وارد کنید") }
    MaterialTheme {
        Surface(Modifier.fillMaxSize()) {
            Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center) {
                Text("بهشور", style = MaterialTheme.typography.headlineLarge)
                Spacer(Modifier.height(20.dp))
                Text("ورود به حساب")
                Spacer(Modifier.height(12.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(selected = role == "manager", onClick = { role = "manager" }, label = { Text("مدیر") })
                    FilterChip(selected = role == "driver", onClick = { role = "driver" }, label = { Text("راننده") })
                }
                OutlinedTextField(value = username, onValueChange = { username = it }, label = { Text("نام کاربری") }, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(value = pin, onValueChange = { pin = it }, label = { Text("رمز یا کد ورود") }, visualTransformation = PasswordVisualTransformation(), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password), modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(16.dp))
                Button(onClick = { message = "اتصال امن سرور هنوز در حال تکمیل است؛ فعلاً ورود انجام نمی‌شود." }, modifier = Modifier.fillMaxWidth()) { Text("ورود") }
                Spacer(Modifier.height(12.dp))
                Text(message, style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}
