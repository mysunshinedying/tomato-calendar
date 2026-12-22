package com.mango.mycalendar

import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import java.io.File

/** 폰의 SQLite. */
class AndroidDb(file: File) : Db {
    private val db = SQLiteDatabase.openOrCreateDatabase(file, null)

    override fun query(sql: String, args: List<Any?>): List<List<Any?>> =
        db.rawQuery(sql, args.map { it.toString() }.toTypedArray()).use { c ->
            val out = mutableListOf<List<Any?>>()
            while (c.moveToNext()) out += (0 until c.columnCount).map { i ->
                when (c.getType(i)) {
                    Cursor.FIELD_TYPE_INTEGER -> c.getLong(i)
                    Cursor.FIELD_TYPE_FLOAT -> c.getDouble(i)
                    Cursor.FIELD_TYPE_NULL -> null
                    else -> c.getString(i)
                }
            }
            out
        }

    override fun exec(sql: String, args: List<Any?>) = db.execSQL(sql, args.toTypedArray())

    override fun <T> tx(block: () -> T): T {
        db.beginTransaction()
        try {
            return block().also { db.setTransactionSuccessful() }
        } finally {
            db.endTransaction()
        }
    }
}
