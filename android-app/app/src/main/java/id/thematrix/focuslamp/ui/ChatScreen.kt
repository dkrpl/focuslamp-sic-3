package id.thematrix.focuslamp.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import id.thematrix.focuslamp.core.BridgeStatus
import id.thematrix.focuslamp.core.Chat
import id.thematrix.focuslamp.core.ChatMessage

@Composable
fun ChatScreen(
    messages: List<ChatMessage>,
    bridge: BridgeStatus,
    nowMs: Long,
    busy: Boolean,
    onAsk: (String) -> Unit,
) {
    var input by rememberSaveable { mutableStateOf("") }
    val listState = rememberLazyListState()
    LaunchedEffect(messages.size) {
        if (messages.isNotEmpty()) listState.animateScrollToItem(messages.size - 1)
    }
    fun send(text: String) {
        if (text.isNotBlank() && !busy) {
            onAsk(text); input = ""
        }
    }

    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
        Text("Tanya AI", fontSize = 22.sp, fontWeight = FontWeight.ExtraBold, color = FL.Ink, modifier = Modifier.padding(top = 16.dp))
        Text("Jawaban memakai data sensor & riwayat belajarmu, sama seperti di dashboard web.", fontSize = 13.sp, color = FL.Muted)
        Box(Modifier.padding(vertical = 8.dp)) { BridgeBanner(bridge, nowMs) }

        LazyColumn(
            state = listState,
            modifier = Modifier.weight(1f).fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (messages.isEmpty()) {
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("Coba tanyakan:", fontSize = 13.sp, color = FL.Muted)
                        Chat.QUICK_QUESTIONS.forEach { q ->
                            SuggestionChip(onClick = { send(q) }, label = { Text(q, fontSize = 13.sp) })
                        }
                    }
                }
            }
            items(messages, key = { it.id }) { m -> Bubble(m) }
        }

        Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(
                value = input,
                onValueChange = { if (it.length <= Chat.MAX_QUESTION) input = it },
                modifier = Modifier.weight(1f),
                placeholder = { Text("Tulis pertanyaan…") },
                maxLines = 3,
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = { send(input) }),
            )
            IconButton(onClick = { send(input) }, enabled = !busy && input.isNotBlank()) {
                Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "Kirim", tint = if (busy) FL.Off else FL.Teal)
            }
        }
    }
}

@Composable
private fun Bubble(m: ChatMessage) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = if (m.fromUser) Arrangement.End else Arrangement.Start) {
        Column(
            Modifier.widthIn(max = 300.dp)
                .clip(RoundedCornerShape(16.dp))
                .background(if (m.fromUser) FL.Teal else Color.White)
                .padding(12.dp),
        ) {
            Text(m.text, color = if (m.fromUser) Color.White else if (m.pending) FL.Muted else FL.Ink, fontSize = 14.sp)
            val src = Chat.providerLabel(m.provider)
            if (!m.fromUser && src.isNotEmpty()) Text("Sumber: $src", fontSize = 11.sp, color = FL.Muted)
        }
    }
}
